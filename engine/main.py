#!/usr/bin/env python3
"""Motor de Super Mouse Gestures: punto de entrada.

`--list` y `--probe` (andamiaje) y `--run`: el bucle de captura (corte A1). Los mensajes
de diagnóstico van en inglés (regla de la skill de plugins: logs sin traducir); lo que
ve el usuario lo pinta el plugin QML desde i18n/.
"""

import argparse
import ctypes
import json
import math
import os
import select
import signal
import sys
import threading
import time

import apps as apps_mod
import devices
import hypr
import rules as rules_mod
from recognizer import Recognizer


def cmd_list(as_json: bool) -> int:
    mice = devices.physical_mice()
    rows = [{"name": d.name, "event": d.event, "phys": d.phys, "readable": devices.readable(d)}
            for d in mice]
    if as_json:
        print(json.dumps(rows))
    else:
        for r in rows:
            print(f"{r['event']:<9} {r['name']:<40} {r['phys']}{'' if r['readable'] else '  (no access)'}")
    return 0 if rows else 1


def cmd_probe(seconds: float, include_test: bool) -> int:
    """Lee SIN tomar (sin EVIOCGRAB) todos los ratones unos segundos y dice cuál se movió.
    El ratón sigue funcionando normal mientras tanto: solo se escucha."""
    every = devices.physical_mice(include_test)
    mice = [d for d in every if devices.readable(d)]
    fds = {}
    for d in mice:
        try:
            fds[os.open(d.path, os.O_RDONLY | os.O_NONBLOCK)] = d
        except OSError:
            continue
    counts = {fd: 0 for fd in fds}
    end = time.monotonic() + seconds
    live = set(fds)
    try:
        while live and (left := end - time.monotonic()) > 0:
            ready, _, _ = select.select(list(live), [], [], left)
            for fd in ready:
                try:
                    data = os.read(fd, devices.EVENT_SIZE * 64)
                except BlockingIOError:
                    continue
                except OSError:
                    # Se desconectó mientras escuchaba: cuenta lo que llevaba y deja de leerlo.
                    live.discard(fd)
                    continue
                counts[fd] += sum(1 for t, c, _ in devices.unpack_events(data)
                                  if t == devices.EV_REL and c in (devices.REL_X, devices.REL_Y))
    finally:
        for fd in fds:
            os.close(fd)
    rows = sorted(({"name": fds[fd].name, "event": fds[fd].event, "phys": fds[fd].phys,
                    "moves": n} for fd, n in counts.items()), key=lambda r: -r["moves"])
    pick = rows[0] if rows and rows[0]["moves"] > 0 else None
    # noAccess = ratones que hay pero no se dejan leer: sin acceso, Detectar dice qué orden falta.
    print(json.dumps({"pick": pick, "all": rows, "noAccess": len(every) - len(mice)}))
    return 0 if pick else 1


_emit_lock = threading.Lock()   # los puntos de la raya salen de otro hilo


def emit(ev: str, **fields) -> None:
    """Un evento para el servicio QML: una línea JSON por stdout (DATOS.md, «Mensajes»)."""
    line = json.dumps({"ev": ev, **fields})
    with _emit_lock:
        print(line, flush=True)
    if ev in ("error", "ready", "lost"):
        # stderr = engine.log (lo recoge el servicio): queda rastro de arranques y fallos.
        print(time.strftime("%H:%M:%S ") + line, file=sys.stderr, flush=True)


class PointFeed(threading.Thread):
    """Puntos de la raya (`hudStyle: "trail"`, ESQUEMA M3.T4.S2): la posición REAL del cursor ~60
    veces por segundo mientras dura el gesto. Va en un hilo para que una consulta lenta a Hyprland
    nunca frene el ratón; los deltas no sirven porque la aceleración los desvía de lo que se ve.
    Cada gesto tiene su número (`gen`): un punto de un gesto ya terminado no se emite nunca."""

    INTERVAL = 1 / 60

    def __init__(self, where):
        super().__init__(daemon=True)
        self.where = where          # () → (x, y) o None
        self.gen = 0
        self.active = threading.Event()
        self.lock = threading.Lock()

    def begin(self, x, y) -> None:
        with self.lock:
            self.gen += 1
            self.last = (x, y) if x is not None and y is not None else None
            if self.last:
                emit("point", x=x, y=y)
            self.active.set()

    def end(self) -> None:
        with self.lock:
            self.gen += 1
            self.active.clear()

    def run(self) -> None:
        while True:
            self.active.wait()
            gen = self.gen
            try:
                pos = self.where()
            except (OSError, ValueError, KeyError, TypeError):
                pos = None
            with self.lock:
                if pos and gen == self.gen and self.active.is_set() and pos != self.last:
                    self.last = pos
                    emit("point", x=pos[0], y=pos[1])
            time.sleep(self.INTERVAL)


class Capture:
    """La máquina del botón derecho. Todo lo demás pasa tal cual al ratón virtual.

    idle      → nada retenido.
    held      → derecho pulsado y retenido; el movimiento sí pasa (el cursor se mueve).
    gesture   → se pasó moveThreshold: al soltar no habrá clic, sino acción.
    passthru  → otro botón durante el gesto: el derecho se devolvió pulsado y ya es un
                arrastre normal hasta soltarlo (no se pierde un arrastre real). También desde
                el primer instante si la ventana bajo el cursor está en `passthroughApps`.
    aborted   → ESC con el derecho retenido (SIGUSR1, lo manda el atajo temporal del servicio):
                ni clic ni acción; el derecho se suelta sin que el virtual lo vea nunca.
    """

    def __init__(self, out, move_threshold: int, recognizer: Recognizer, ruleset, dry_action: bool,
                 fake_context=None, points: bool = False, passthrough=()):
        self.out = out
        self.threshold = move_threshold
        self.rec = recognizer
        self.ruleset = ruleset
        self.fake_context = fake_context  # solo pruebas: no depender de la ventana real
        self.dry_action = dry_action
        self.state = "idle"
        self.dx = self.dy = 0
        self.context = {}
        self.passthrough = list(passthrough)   # regex compiladas (rules.compile_passthrough)
        self.feed = None
        self.record_until = 0.0   # grabar (C1): hasta cuándo vale la petición de la ventana
        if points:
            self.feed = PointFeed(self._fake_point if fake_context else self._cursor)
            self.feed.start()

    def _cursor(self):
        pos = hypr.query("cursorpos")
        return pos["x"], pos["y"]

    def _fake_point(self):
        # Pruebas: el cursor no se mueve (el test toma el virtual), así que el punto sale de los deltas.
        return self.context["x"] + self.dx, self.context["y"] + self.dy

    def _stop_points(self) -> None:
        if self.feed:
            self.feed.end()

    def handle(self, etype: int, code: int, value: int) -> None:
        if etype == devices.EV_KEY and code == devices.BTN_RIGHT:
            self._right(value)
        elif etype == devices.EV_KEY and value == 1 and self.state in ("held", "gesture"):
            # Otro botón con el derecho retenido: se devuelve el derecho y se sigue normal.
            self.out.emit(devices.EV_KEY, devices.BTN_RIGHT, 1, syn=True)
            self.state = "passthru"
            self._stop_points()
            emit("cancel")
            self.out.emit(etype, code, value)
        elif etype == devices.EV_REL:
            self.out.emit(etype, code, value)
            if self.state == "held" or self.state == "gesture":
                mx, my = (value, 0) if code == devices.REL_X else (0, value) if code == devices.REL_Y else (0, 0)
                self.dx += mx
                self.dy += my
                if self.state == "held" and math.hypot(self.dx, self.dy) > self.threshold:
                    self.state = "gesture"
                    # El servicio pone ESC (atajo temporal) mientras dure el gesto.
                    emit("start", x=self.context.get("x"), y=self.context.get("y"))
                    if self.feed:
                        self.feed.begin(self.context.get("x"), self.context.get("y"))
                if (mx or my) and self.rec.feed(mx, my):
                    # Grabando no se anuncia acción: el gesto no se va a ejecutar.
                    rule = None if self.recording else self._rule()
                    emit("seq", seq=self.rec.sequence, x=self.context.get("x"), y=self.context.get("y"),
                         **(rule.describe() if rule else {"match": None, "label": None}),
                         **{"class": self.context.get("class", "")})
        elif etype in (devices.EV_KEY, devices.EV_SYN):
            self.out.emit(etype, code, value)
        # EV_MSC (scancodes) no se re-emite: el virtual no lo declara y nadie lo usa.

    def _right(self, value: int) -> None:
        if value == 2:  # autorrepetición: no aplica a un botón retenido
            return
        if value == 1:
            if self.state == "idle":
                self.state, self.dx, self.dy = "held", 0, 0
                self.rec.reset()
                # Se relee gestures.json aquí (si cambió): el usuario lo edita a mano en la A.
                for msg in self.ruleset.maybe_reload():
                    emit("error", msg=msg)
                self.context = dict(self.fake_context) if self.fake_context else hypr.context_at_cursor()
                if rules_mod.passes_through(self.passthrough, self.context.get("class", "")):
                    # App excluida (juegos, apps que arrastran con el derecho): el derecho pasa ya.
                    self.out.emit(devices.EV_KEY, devices.BTN_RIGHT, 1, syn=True)
                    self.state = "passthru"
            return
        # value == 0: soltar
        if self.state == "held":
            # Sin gesto: exactamente un clic derecho, en el sitio donde se soltó.
            self.out.emit(devices.EV_KEY, devices.BTN_RIGHT, 1, syn=True)
            self.out.emit(devices.EV_KEY, devices.BTN_RIGHT, 0, syn=True)
            emit("click")
        elif self.state == "gesture":
            self._stop_points()
            if self.recording:
                self.record_until = 0.0
                emit("recorded", seq=self.rec.sequence if self.rec.valid else "")
            else:
                self._act()
        elif self.state == "passthru":
            self.out.emit(devices.EV_KEY, devices.BTN_RIGHT, 0, syn=True)
        # aborted: el virtual nunca vio el derecho pulsado → no se emite nada.
        self.state = "idle"

    RECORD_SECONDS = 30   # si nadie dibuja, la petición caduca y todo vuelve a ser normal

    @property
    def recording(self) -> bool:
        return time.monotonic() < self.record_until

    def arm_record(self) -> None:
        """SIGUSR2 (la ventana de ajustes pulsó «Grabar»): el siguiente gesto se devuelve en vez de
        ejecutarse. Un clic no cuenta: pasa normal y se sigue esperando el gesto."""
        self.record_until = time.monotonic() + self.RECORD_SECONDS

    def abort(self) -> None:
        """SIGUSR1. Durante el gesto (ESC): se abandona sin clic ni acción (el movimiento sigue
        pasando). Sin gesto en curso y grabando: la ventana canceló «Grabar» (C4); se desarma y se
        avisa con `recorded` + `cancelled`, así el siguiente gesto vuelve a ejecutarse."""
        if self.state in ("held", "gesture"):
            self.state = "aborted"
            self._stop_points()
            emit("cancel", reason="esc")
        elif self.recording:
            self.record_until = 0.0
            emit("recorded", seq="", cancelled=True)

    def _rule(self):
        if not self.rec.valid:
            return None
        return rules_mod.choose(self.ruleset.rules, self.rec.sequence, self.context.get("class", ""))

    def _act(self) -> None:
        rule = self._rule()
        argv = rule.command(self.context) if rule else None
        emit("end", seq=self.rec.sequence, matched=rule is not None,
             **(rule.describe() if rule else {"match": None, "label": None}),
             argv=argv, dx=self.dx, dy=self.dy, address=self.context.get("address", ""),
             dry=self.dry_action, **{"class": self.context.get("class", "")})
        if argv and not self.dry_action:
            try:
                hypr.run_argv(argv)
            except OSError as e:  # comando que no existe: se avisa, el ratón sigue
                emit("error", msg=f"action failed: {argv[0]}: {e.strerror}")

    def shutdown(self) -> None:
        # Al apagar: si el virtual tiene el derecho pulsado (passthru) se suelta; si estaba
        # retenido (held/gesture) el virtual nunca lo pulsó, así que no sale ningún clic.
        if self.state == "passthru":
            self.out.emit(devices.EV_KEY, devices.BTN_RIGHT, 0, syn=True)
        self._stop_points()
        self.state = "idle"


def cmd_run(args) -> int:
    try:
        wanted = json.loads(args.devices_json)
    except ValueError:
        emit("error", msg="--devices-json is not valid JSON")
        return 2
    chosen = devices.select_devices(wanted)
    if not chosen:
        emit("error", msg="no chosen mouse is connected", wanted=wanted)
        return 3
    # Sin acceso (ni la regla de bin/setup-access ni el grupo input): se dice claro y se sale con 4,
    # para que el servicio enseñe la orden en vez de un fallo genérico.
    missing = ([] if os.access("/dev/uinput", os.W_OK) else ["/dev/uinput"]) \
        + [d.path for d in chosen if not devices.readable(d)]
    if missing:
        emit("error", msg="no access to " + ", ".join(missing) + ": run bin/setup-access (README, Requirements)")
        return 4

    # Si el servicio (padre) muere, el kernel nos manda SIGTERM: el ratón nunca queda tomado
    # por un motor huérfano.
    PR_SET_PDEATHSIG = 1
    ctypes.CDLL(None, use_errno=True).prctl(PR_SET_PDEATHSIG, signal.SIGTERM)

    stop_r, stop_w = os.pipe()
    os.set_blocking(stop_w, False)
    signal.set_wakeup_fd(stop_w)
    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP, signal.SIGUSR1, signal.SIGUSR2):
        signal.signal(sig, lambda *_: None)

    keys, rels = devices.capabilities(chosen)
    fds = {}
    out = None
    try:
        out = devices.UInputMouse(args.virtual_name, keys=keys, rels=rels)
        def take(found) -> list:
            """Abre y toma los elegidos que aún no lo están. Devuelve los nuevos."""
            open_paths = {d.path for d in fds.values()}
            new = []
            for d in found:
                if d.path in open_paths:
                    continue
                fd = os.open(d.path, os.O_RDONLY | os.O_NONBLOCK)
                try:
                    held = devices.grab_when_idle(fd)
                except OSError:
                    os.close(fd)
                    raise
                if held:
                    emit("error", msg=f"{d.name}: grabbed with buttons still down {held}")
                fds[fd] = d
                new.append(d)
            return new

        take(chosen)
        expected = len(chosen)
        passthrough, bad = rules_mod.compile_passthrough(json.loads(args.passthrough_json or "[]"))
        ruleset = rules_mod.RuleSet(args.gestures)
        ruleset.ensure_default()
        for msg in ruleset.maybe_reload():
            emit("error", msg=msg)
        cap = Capture(out, args.move_threshold, Recognizer(args.segment_min, args.max_segments, args.diagonals),
                      ruleset, args.dry_action,
                      json.loads(args.fake_context) if args.fake_context else None, args.points,
                      passthrough)
        emit("ready", devices=[{"name": d.name, "phys": d.phys, "event": d.event} for d in chosen])
        for msg in bad:   # tras ready: el servicio ya escucha y el motor sigue con las buenas
            emit("error", msg=msg)
        while True:
            # Falta algún ratón (se desconectó): se mira cada segundo si volvió (M1.T3.S3).
            ready, _, _ = select.select([stop_r, *fds], [], [], 1.0 if len(fds) < expected else None)
            if not ready and len(fds) < expected:
                try:
                    back = take(devices.select_devices(wanted))
                except OSError as e:  # aún no se deja abrir (udev le está dando permisos)
                    back = []
                    emit("error", msg=f"mouse not ready yet: {e.strerror}")
                if back:
                    emit("ready", devices=[{"name": d.name, "phys": d.phys, "event": d.event}
                                           for d in fds.values()], again=True)
                continue
            if stop_r in ready:
                # set_wakeup_fd escribe el número de cada señal: SIGUSR1 = ESC, SIGUSR2 = grabar el
                # siguiente gesto; cualquier otra, salir.
                sigs = set(os.read(stop_r, 64))
                if sigs - {signal.SIGUSR1, signal.SIGUSR2}:
                    break
                if signal.SIGUSR1 in sigs:
                    cap.abort()
                if signal.SIGUSR2 in sigs:
                    cap.arm_record()
                ready = [fd for fd in ready if fd != stop_r]
            for fd in ready:
                try:
                    data = os.read(fd, devices.EVENT_SIZE * 64)
                except BlockingIOError:
                    continue
                except OSError as e:
                    # Ratón desconectado (ENODEV): el motor sigue vivo con el virtual y lo espera.
                    # Un gesto a medias se abandona (sin clic): el derecho físico ya no existe.
                    lost = fds.pop(fd)
                    os.close(fd)
                    if cap.state in ("held", "gesture"):
                        cap.abort()
                    cap.shutdown()
                    emit("lost", name=lost.name, reason=e.strerror)
                    break
                for etype, code, value in devices.unpack_events(data):
                    cap.handle(etype, code, value)
        cap.shutdown()
        return 0
    finally:
        for fd in fds:
            try:
                devices.grab(fd, False)
            except OSError:
                pass
            os.close(fd)
        if out is not None:
            out.close()


def cmd_explain(args) -> int:
    """Sin ratón: qué regla ejecutaría una secuencia sobre una class (para probar gestures.json)."""
    if not args.gestures:
        print("--explain needs --gestures", file=sys.stderr)
        return 2
    ruleset = rules_mod.RuleSet(args.gestures)
    errors = ruleset.maybe_reload()
    rule = rules_mod.choose(ruleset.rules, args.explain, args.window_class)
    print(json.dumps({"errors": errors, "matched": rule is not None,
                      **(rule.describe() if rule else {}),
                      "scope": (rule.app.pattern if rule and rule.app else "global") if rule else None,
                      "argv": rule.command({"class": args.window_class}) if rule else None}))
    return 0 if rule else 1


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="super-mouse-gestures-engine")
    parser.add_argument("--list", action="store_true", help="list physical mice (no grab)")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    parser.add_argument("--probe", type=float, metavar="SECONDS", nargs="?", const=5.0,
                        help="listen (no grab) and report which mouse moved")
    parser.add_argument("--include-test", action="store_true", help="also consider the test mouse")
    parser.add_argument("--run", action="store_true", help="grab the chosen mice and recognise gestures")
    parser.add_argument("--devices-json", help='settings.devices, e.g. [{"name": "...", "phys": "..."}]')
    parser.add_argument("--move-threshold", type=int, help="settings.moveThreshold")
    parser.add_argument("--segment-min", type=int, help="settings.segmentMin")
    parser.add_argument("--diagonals", action="store_true", help="settings.diagonals: also read 9/7/3/1 (diagonals)")
    parser.add_argument("--max-segments", type=int, help="settings.maxSegments")
    parser.add_argument("--dry-action", action="store_true", help="report the action, do not run it")
    parser.add_argument("--gestures", help="path of gestures.json (created with defaults if missing)")
    parser.add_argument("--points", action="store_true", help="emit cursor points during a gesture (trail)")
    parser.add_argument("--passthrough-json", help='settings.passthroughApps, e.g. ["^steam_app_"]')
    # Pruebas: un virtual con otro nombre, para que el test nunca tome el del motor real.
    parser.add_argument("--virtual-name", default=devices.VIRTUAL_NAME, help=argparse.SUPPRESS)
    parser.add_argument("--fake-context", help=argparse.SUPPRESS)  # pruebas: JSON {x,y,address,class,workspace}
    parser.add_argument("--apps", action="store_true", help="list installed apps (name + window class) as JSON")
    parser.add_argument("--explain", metavar="SEQ", help="print which rule a sequence runs (with --class)")
    parser.add_argument("--class", dest="window_class", default="", help="window class for --explain")
    args = parser.parse_args(argv)
    if args.apps:
        print(json.dumps(apps_mod.list_apps()))
        return 0
    if args.explain is not None:
        return cmd_explain(args)
    if args.run:
        # Los valores los decide Settings.js (un solo sitio): aquí no hay defectos.
        if None in (args.devices_json, args.move_threshold, args.segment_min, args.max_segments, args.gestures):
            parser.error("--run needs --devices-json, --move-threshold, --segment-min, --max-segments, --gestures")
        return cmd_run(args)
    if args.list:
        return cmd_list(args.json)
    if args.probe is not None:
        return cmd_probe(args.probe, args.include_test)
    parser.print_help(sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
