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
import time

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
    mice = [d for d in devices.physical_mice(include_test) if devices.readable(d)]
    fds = {}
    for d in mice:
        try:
            fds[os.open(d.path, os.O_RDONLY | os.O_NONBLOCK)] = d
        except OSError:
            continue
    counts = {fd: 0 for fd in fds}
    end = time.monotonic() + seconds
    try:
        while (left := end - time.monotonic()) > 0:
            ready, _, _ = select.select(list(fds), [], [], left)
            for fd in ready:
                try:
                    data = os.read(fd, devices.EVENT_SIZE * 64)
                except BlockingIOError:
                    continue
                counts[fd] += sum(1 for t, c, _ in devices.unpack_events(data)
                                  if t == devices.EV_REL and c in (devices.REL_X, devices.REL_Y))
    finally:
        for fd in fds:
            os.close(fd)
    rows = sorted(({"name": fds[fd].name, "event": fds[fd].event, "phys": fds[fd].phys,
                    "moves": n} for fd, n in counts.items()), key=lambda r: -r["moves"])
    pick = rows[0] if rows and rows[0]["moves"] > 0 else None
    print(json.dumps({"pick": pick, "all": rows}))
    return 0 if pick else 1


def emit(ev: str, **fields) -> None:
    """Un evento para el servicio QML: una línea JSON por stdout (DATOS.md, «Mensajes»)."""
    line = json.dumps({"ev": ev, **fields})
    print(line, flush=True)
    if ev in ("error", "ready"):
        # stderr = engine.log (lo recoge el servicio): queda rastro de arranques y fallos.
        print(time.strftime("%H:%M:%S ") + line, file=sys.stderr, flush=True)


class Capture:
    """La máquina del botón derecho. Todo lo demás pasa tal cual al ratón virtual.

    idle      → nada retenido.
    held      → derecho pulsado y retenido; el movimiento sí pasa (el cursor se mueve).
    gesture   → se pasó moveThreshold: al soltar no habrá clic, sino acción.
    passthru  → otro botón durante el gesto: el derecho se devolvió pulsado y ya es un
                arrastre normal hasta soltarlo (no se pierde un arrastre real).
    """

    def __init__(self, out, move_threshold: int, recognizer: Recognizer, ruleset, dry_action: bool,
                 fake_context=None):
        self.out = out
        self.threshold = move_threshold
        self.rec = recognizer
        self.ruleset = ruleset
        self.fake_context = fake_context  # solo pruebas: no depender de la ventana real
        self.dry_action = dry_action
        self.state = "idle"
        self.dx = self.dy = 0
        self.context = {}

    def handle(self, etype: int, code: int, value: int) -> None:
        if etype == devices.EV_KEY and code == devices.BTN_RIGHT:
            self._right(value)
        elif etype == devices.EV_KEY and value == 1 and self.state in ("held", "gesture"):
            # Otro botón con el derecho retenido: se devuelve el derecho y se sigue normal.
            self.out.emit(devices.EV_KEY, devices.BTN_RIGHT, 1, syn=True)
            self.state = "passthru"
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
                if (mx or my) and self.rec.feed(mx, my):
                    rule = self._rule()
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
            return
        # value == 0: soltar
        if self.state == "held":
            # Sin gesto: exactamente un clic derecho, en el sitio donde se soltó.
            self.out.emit(devices.EV_KEY, devices.BTN_RIGHT, 1, syn=True)
            self.out.emit(devices.EV_KEY, devices.BTN_RIGHT, 0, syn=True)
            emit("click")
        elif self.state == "gesture":
            self._act()
        elif self.state == "passthru":
            self.out.emit(devices.EV_KEY, devices.BTN_RIGHT, 0, syn=True)
        self.state = "idle"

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

    # Si el servicio (padre) muere, el kernel nos manda SIGTERM: el ratón nunca queda tomado
    # por un motor huérfano.
    PR_SET_PDEATHSIG = 1
    ctypes.CDLL(None, use_errno=True).prctl(PR_SET_PDEATHSIG, signal.SIGTERM)

    stop_r, stop_w = os.pipe()
    os.set_blocking(stop_w, False)
    signal.set_wakeup_fd(stop_w)
    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(sig, lambda *_: None)

    keys, rels = devices.capabilities(chosen)
    fds = {}
    out = None
    try:
        out = devices.UInputMouse(args.virtual_name, keys=keys, rels=rels)
        for d in chosen:
            fd = os.open(d.path, os.O_RDONLY | os.O_NONBLOCK)
            fds[fd] = d
            devices.grab(fd)
        ruleset = rules_mod.RuleSet(args.gestures)
        ruleset.ensure_default()
        for msg in ruleset.maybe_reload():
            emit("error", msg=msg)
        cap = Capture(out, args.move_threshold, Recognizer(args.segment_min, args.max_segments),
                      ruleset, args.dry_action,
                      json.loads(args.fake_context) if args.fake_context else None)
        emit("ready", devices=[{"name": d.name, "phys": d.phys, "event": d.event} for d in chosen])
        while True:
            ready, _, _ = select.select([stop_r, *fds], [], [])
            if stop_r in ready:
                break
            for fd in ready:
                try:
                    data = os.read(fd, devices.EVENT_SIZE * 64)
                except BlockingIOError:
                    continue
                except OSError as e:  # ratón desconectado (ENODEV): se sale limpio
                    emit("error", msg=f"mouse lost: {fds[fd].name}: {e.strerror}")
                    return 4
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
    parser.add_argument("--max-segments", type=int, help="settings.maxSegments")
    parser.add_argument("--dry-action", action="store_true", help="report the action, do not run it")
    parser.add_argument("--gestures", help="path of gestures.json (created with defaults if missing)")
    # Pruebas: un virtual con otro nombre, para que el test nunca tome el del motor real.
    parser.add_argument("--virtual-name", default=devices.VIRTUAL_NAME, help=argparse.SUPPRESS)
    parser.add_argument("--fake-context", help=argparse.SUPPRESS)  # pruebas: JSON {x,y,address,class,workspace}
    parser.add_argument("--explain", metavar="SEQ", help="print which rule a sequence runs (with --class)")
    parser.add_argument("--class", dest="window_class", default="", help="window class for --explain")
    args = parser.parse_args(argv)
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
