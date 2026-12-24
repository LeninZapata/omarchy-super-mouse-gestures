"""Corte A1 (ESQUEMA M1, M8.T1.S2): el motor de verdad sobre el ratón de pruebas.

El motor toma «SMG test mouse»; el test toma el ratón virtual del motor y lee lo que sale. Como
los dos están tomados, Hyprland no ve nada: el cursor de Lenin no se mueve.
Correr: python3 -m unittest tests.test_capture -v   (desde la raíz del proyecto)
"""

import json
import os
import queue
import select
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "engine"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import devices  # noqa: E402
from fake_mouse import FakeMouse  # noqa: E402

R = devices.BTN_RIGHT
L = devices.BTN_LEFT


class EngineHarness(unittest.TestCase):
    """El motor real sobre el ratón falso, con el virtual de pruebas tomado. Sin pruebas propias."""
    # La ventana «bajo el cursor» es fija: el resultado no depende del escritorio de Lenin.
    CONTEXT = {"x": 100, "y": 100, "address": "0xtest", "class": "test.app", "workspace": "1"}
    EXTRA = []   # argumentos de más (TrailPoints añade --points)
    SKIP = {"start"}   # eventos que las pruebas de captura no miran (salvo raw=True)

    def gestures_path(self):
        # Reglas por defecto en una carpeta temporal: el gestures.json de Lenin no se toca.
        self.tmp = tempfile.TemporaryDirectory()
        return os.path.join(self.tmp.name, "gestures.json")

    def setUp(self):
        # Si setUp falla, unittest NO llama a tearDown: sin esto, el motor y el ratón falso quedan
        # vivos y los siguientes tests chocan con EBUSY (pasó en B3).
        try:
            self._start()
        except BaseException:
            self.tearDown()
            raise

    def _start(self):
        self.fake = FakeMouse()
        wanted = json.dumps([{"name": devices.TEST_NAME, "phys": ""}])
        self.proc = subprocess.Popen(
            [sys.executable, os.path.join(ROOT, "engine", "main.py"), "--run", "--include-test",
             "--devices-json", wanted, "--move-threshold", "12", "--segment-min", "40",
             "--max-segments", "6", "--dry-action", "--gestures", self.gestures_path(),
             "--fake-context", json.dumps(self.CONTEXT),
             "--virtual-name", devices.TEST_VIRTUAL_NAME, *self.EXTRA],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        # Un hilo lee stdout: con select sobre un pipe con búfer se pierden líneas ya leídas.
        self.events = queue.Queue()
        threading.Thread(target=self._pump, daemon=True).start()
        first = self.next_event(3.0)
        self.assertEqual(first and first["ev"], "ready", f"engine did not start: {first} {self.stderr()}")
        # Nunca VIRTUAL_NAME: ese es el del motor real de Lenin si está encendido.
        virt = devices.wait_for(devices.TEST_VIRTUAL_NAME)
        self.assertIsNotNone(virt, "virtual mouse not found")
        self.vfd = os.open(virt.path, os.O_RDONLY | os.O_NONBLOCK)
        devices.grab(self.vfd)

    def tearDown(self):
        proc = getattr(self, "proc", None)
        if proc is not None:
            if proc.poll() is None:
                proc.send_signal(signal.SIGTERM)
                proc.wait(3)
            proc.stdout.close()
            proc.stderr.close()
        if getattr(self, "vfd", None) is not None:
            os.close(self.vfd)
            self.vfd = None
        if getattr(self, "fake", None) is not None:
            self.fake.close()
        if getattr(self, "tmp", None) is not None:
            self.tmp.cleanup()

    # -- ayudas ------------------------------------------------------------
    def stderr(self):
        return self.proc.stderr.read() if self.proc.poll() is not None else ""

    def _pump(self):
        for line in self.proc.stdout:
            self.events.put(json.loads(line))

    def next_event(self, timeout=1.0, raw=False):
        end = time.monotonic() + timeout
        while (left := end - time.monotonic()) > 0:
            try:
                ev = self.events.get(timeout=left)
            except queue.Empty:
                return None
            if raw or ev["ev"] not in self.SKIP:
                return ev
        return None

    def virtual_output(self, quiet=0.25):
        """Todo lo que sacó el virtual hasta que se queda callado; sin SYN."""
        events = []
        while True:
            ready, _, _ = select.select([self.vfd], [], [], quiet)
            if not ready:
                return [e for e in events if e[0] != devices.EV_SYN]
            try:
                events += devices.unpack_events(os.read(self.vfd, devices.EVENT_SIZE * 256))
            except OSError:  # el motor ya destruyó el virtual (pruebas de apagado)
                return [e for e in events if e[0] != devices.EV_SYN]

    def drag(self, dx=0, dy=0, steps=10):
        for _ in range(steps):
            self.fake.move(dx // steps, dy // steps)
            time.sleep(0.005)

    def buttons(self, events):
        return [(c, v) for t, c, v in events if t == devices.EV_KEY]

    def rel_sum(self, events, code):
        return sum(v for t, c, v in events if t == devices.EV_REL and c == code)



class EngineOnFakeMouse(EngineHarness):
    # -- pruebas -----------------------------------------------------------
    def test_click_is_returned_exactly_once(self):
        self.fake.button(R, True)
        self.fake.button(R, False)
        out = self.virtual_output()
        self.assertEqual(self.buttons(out), [(R, 1), (R, 0)])
        self.assertEqual(self.next_event()["ev"], "click")

    def test_small_move_still_counts_as_click(self):
        self.fake.button(R, True)
        self.fake.move(5, 3)
        self.fake.button(R, False)
        out = self.virtual_output()
        self.assertEqual(self.buttons(out), [(R, 1), (R, 0)])
        self.assertEqual(self.rel_sum(out, devices.REL_X), 5)
        self.assertEqual(self.next_event()["ev"], "click")

    def test_gesture_swallows_the_right_button(self):
        self.fake.button(R, True)
        self.drag(dy=200)
        self.fake.button(R, False)
        out = self.virtual_output()
        self.assertEqual(self.buttons(out), [], "no right button may reach the apps")
        self.assertEqual(self.rel_sum(out, devices.REL_Y), 200, "the cursor still moves")
        seq = self.next_event()
        self.assertEqual((seq["ev"], seq["seq"], seq["match"]), ("seq", "D", "window.minimize"))
        ev = self.next_event()
        self.assertEqual((ev["ev"], ev["seq"], ev["dy"], ev["dry"]), ("end", "D", 200, True))

    def test_sequence_is_reported_letter_by_letter(self):
        self.fake.button(R, True)
        self.drag(dy=150)
        self.drag(dx=150)
        self.fake.button(R, False)
        self.virtual_output()
        evs = [self.next_event() for _ in range(3)]
        self.assertEqual([(e["ev"], e["seq"]) for e in evs], [("seq", "D"), ("seq", "DR"), ("end", "DR")])
        self.assertFalse(evs[2]["matched"], "DR has no rule by default: red border")

    def test_everything_else_passes_untouched(self):
        self.fake.emit(devices.EV_REL, devices.REL_WHEEL, -1)
        self.fake.emit(devices.EV_REL, devices.REL_WHEEL_HI_RES, -120, syn=True)
        for code in (L, devices.BTN_MIDDLE, devices.BTN_SIDE, devices.BTN_EXTRA):
            self.fake.button(code, True)
            self.fake.button(code, False)
        self.fake.move(7, -4)
        out = self.virtual_output()
        self.assertEqual(self.rel_sum(out, devices.REL_WHEEL), -1)
        self.assertEqual(self.rel_sum(out, devices.REL_WHEEL_HI_RES), -120)
        self.assertEqual(self.buttons(out), [(L, 1), (L, 0), (devices.BTN_MIDDLE, 1), (devices.BTN_MIDDLE, 0),
                                             (devices.BTN_SIDE, 1), (devices.BTN_SIDE, 0),
                                             (devices.BTN_EXTRA, 1), (devices.BTN_EXTRA, 0)])
        self.assertEqual((self.rel_sum(out, devices.REL_X), self.rel_sum(out, devices.REL_Y)), (7, -4))

    def test_other_button_during_gesture_gives_the_right_back(self):
        self.fake.button(R, True)
        self.drag(dx=60)
        self.fake.button(L, True)
        self.fake.button(L, False)
        self.fake.button(R, False)
        out = self.virtual_output()
        self.assertEqual(self.buttons(out), [(R, 1), (L, 1), (L, 0), (R, 0)])
        evs = [self.next_event() for _ in range(2)]
        self.assertEqual([e["ev"] for e in evs], ["seq", "cancel"])

    def test_sigterm_releases_the_mouse(self):
        self.proc.send_signal(signal.SIGTERM)
        self.assertEqual(self.proc.wait(3), 0)
        fd = os.open(self.fake.dev.path, os.O_RDONLY | os.O_NONBLOCK)
        try:
            devices.grab(fd)  # falla con EBUSY si el motor no lo hubiera soltado
            devices.grab(fd, False)
        finally:
            os.close(fd)
        self.assertIsNone(devices.wait_for(devices.TEST_VIRTUAL_NAME, timeout=0.5), "virtual mouse destroyed")

    def test_sigterm_mid_gesture_sends_no_click(self):
        self.fake.button(R, True)
        self.drag(dy=100)
        self.proc.send_signal(signal.SIGTERM)
        self.assertEqual(self.proc.wait(3), 0)
        self.assertEqual(self.buttons(self.virtual_output()), [])



class EscapeCancels(EngineOnFakeMouse):
    """ESC (B2b, M1.T2.S5): el servicio manda SIGUSR1 mientras dura el gesto."""

    def test_escape_drops_the_gesture_without_click_or_action(self):
        self.fake.button(R, True)
        self.drag(dy=120)
        start = self.next_event(raw=True)
        self.assertEqual(start["ev"], "start", "the service needs this to arm ESC")
        self.assertEqual(self.next_event()["seq"], "D")
        self.proc.send_signal(signal.SIGUSR1)
        self.assertEqual(self.next_event(), {"ev": "cancel", "reason": "esc"})
        self.drag(dx=120)            # seguir moviendo con el derecho retenido: ya no hay gesto
        self.fake.button(R, False)
        out = self.virtual_output()
        self.assertEqual(self.buttons(out), [], "no click and no right button at all")
        self.assertEqual(self.rel_sum(out, devices.REL_X), 120, "the pointer still moves")
        self.assertIsNone(self.next_event(0.3), "no seq and no end after ESC")
        self.assertIsNone(self.proc.poll(), "SIGUSR1 must not stop the engine")
        # Y lo siguiente vuelve a ser normal.
        self.fake.button(R, True)
        self.fake.button(R, False)
        self.assertEqual(self.buttons(self.virtual_output()), [(R, 1), (R, 0)])

    def test_escape_without_a_gesture_does_nothing(self):
        self.proc.send_signal(signal.SIGUSR1)
        self.assertIsNone(self.next_event(0.3))
        self.fake.button(R, True)
        self.fake.button(R, False)
        self.assertEqual(self.buttons(self.virtual_output()), [(R, 1), (R, 0)])


class PassthroughApp(EngineHarness):
    """passthroughApps (B3, M3.T2.S3): sobre esa app el derecho pasa tal cual, sin gesto."""
    EXTRA = ["--passthrough-json", json.dumps(["^test\\.app$", "("])]

    def test_bad_regex_is_reported_and_skipped(self):
        # El "(" roto se avisa tras ready; el bueno sigue valiendo (prueba de abajo).
        ev = self.next_event()
        self.assertEqual(ev["ev"], "error")
        self.assertIn("passthroughApps 1", ev["msg"])

    def test_right_drag_passes_untouched(self):
        self.fake.button(R, True)
        self.drag(dy=120)
        self.drag(dx=120)
        self.fake.button(R, False)
        out = self.virtual_output()
        self.assertEqual(self.buttons(out), [(R, 1), (R, 0)])
        self.assertEqual(out[0][:2], (devices.EV_KEY, R), "the right button goes out first, before the drag")
        self.assertEqual((self.rel_sum(out, devices.REL_X), self.rel_sum(out, devices.REL_Y)), (120, 120))
        evs = [e["ev"] for e in iter(lambda: self.next_event(0.3), None)]
        self.assertNotIn("seq", evs)
        self.assertNotIn("end", evs)


class RecordGesture(EngineHarness):
    """C1 (M7.T1.S3): SIGUSR2 = la ventana pide grabar; el siguiente gesto se devuelve, no se ejecuta."""

    def gesture(self, *moves):
        self.fake.button(R, True)
        for dx, dy in moves:
            self.drag(dx=dx, dy=dy)
            time.sleep(0.05)
        self.fake.button(R, False)

    def test_next_gesture_is_returned_not_run(self):
        self.proc.send_signal(signal.SIGUSR2)
        time.sleep(0.1)
        self.fake.button(R, True)              # un clic no cuenta: pasa normal y se sigue esperando
        self.fake.button(R, False)
        self.assertEqual(self.next_event()["ev"], "click")
        self.gesture((0, 120), (-120, 0))
        evs = [e for e in iter(lambda: self.next_event(0.4), None)]
        self.assertEqual([(e["ev"], e.get("seq")) for e in evs], [("seq", "D"), ("seq", "DL"), ("recorded", "DL")])
        self.assertTrue(all(e.get("match") is None and e.get("label") is None for e in evs[:2]),
                        "no action is announced while recording")
        self.assertEqual(self.buttons(self.virtual_output()), [(R, 1), (R, 0)], "only the click went out")
        # Grabado uno, lo siguiente vuelve a ser normal (D = minimizar, en seco).
        self.gesture((0, 120))
        evs = [e["ev"] for e in iter(lambda: self.next_event(0.4), None)]
        self.assertEqual(evs, ["seq", "end"])

    def test_invalid_gesture_is_returned_empty(self):
        self.proc.send_signal(signal.SIGUSR2)
        time.sleep(0.1)
        self.gesture(*[(0, 120), (120, 0), (0, -120), (-120, 0), (0, 120), (120, 0), (0, -120)])  # 7 > maxSegments 6
        evs = [e for e in iter(lambda: self.next_event(0.4), None)]
        self.assertEqual(evs[-1], {"ev": "recorded", "seq": ""})

    def test_escape_keeps_waiting(self):
        self.proc.send_signal(signal.SIGUSR2)
        time.sleep(0.1)
        self.fake.button(R, True)
        self.drag(dy=120)
        self.next_event()
        self.proc.send_signal(signal.SIGUSR1)
        self.assertEqual(self.next_event(), {"ev": "cancel", "reason": "esc"})
        self.fake.button(R, False)
        self.gesture((120, 0))
        evs = [e for e in iter(lambda: self.next_event(0.4), None)]
        self.assertEqual(evs[-1], {"ev": "recorded", "seq": "R"})

    def test_cancel_without_a_gesture_disarms(self):
        """C4: la ventana cancela «Grabar» (SIGUSR1 sin gesto): el siguiente gesto se ejecuta."""
        self.proc.send_signal(signal.SIGUSR2)
        time.sleep(0.1)
        self.proc.send_signal(signal.SIGUSR1)
        self.assertEqual(self.next_event(), {"ev": "recorded", "seq": "", "cancelled": True})
        self.gesture((0, 120))
        evs = [e["ev"] for e in iter(lambda: self.next_event(0.4), None)]
        self.assertEqual(evs, ["seq", "end"])


class Diagonals(EngineHarness):
    """C3b (M2.T1.S4): con --diagonals, ↗ sale como 9 y una L sigue siendo DR."""
    EXTRA = ["--diagonals"]

    def gesture(self, *moves):
        self.fake.button(R, True)
        for dx, dy in moves:
            self.drag(dx=dx, dy=dy)
            time.sleep(0.05)
        self.fake.button(R, False)

    def end_seq(self):
        evs = [e for e in iter(lambda: self.next_event(0.4), None)]
        ends = [e for e in evs if e["ev"] == "end"]
        self.assertEqual(len(ends), 1, evs)
        return ends[0]["seq"]

    def test_up_right_is_9(self):
        self.gesture((150, -150))
        self.assertEqual(self.end_seq(), "9")

    def test_an_l_is_still_dr(self):
        self.gesture((0, 150), (150, 0))
        self.assertEqual(self.end_seq(), "DR")


class MouseComesBack(EngineHarness):
    """B4 (M1.T3.S3): el ratón se desconecta → `lost`, el motor sigue; vuelve → `ready` again."""

    def unplug_and_back(self):
        self.fake.close()
        lost = self.next_event(2.0, raw=True)
        while lost and lost["ev"] != "lost":
            lost = self.next_event(2.0, raw=True)
        self.assertIsNotNone(lost, "no lost event")
        self.assertEqual(lost["name"], devices.TEST_NAME)
        time.sleep(0.3)
        self.assertIsNone(self.proc.poll(), "the engine must keep running")
        self.fake = FakeMouse()
        back = self.next_event(3.0, raw=True)
        self.assertEqual((back["ev"], back.get("again")), ("ready", True))

    def test_mouse_unplugged_and_plugged_back(self):
        self.unplug_and_back()
        self.fake.button(R, True)
        self.fake.button(R, False)
        self.assertEqual(self.buttons(self.virtual_output()), [(R, 1), (R, 0)], "clicks work again")

    def test_unplugged_mid_gesture_leaves_no_button_down(self):
        self.fake.button(R, True)
        self.drag(dy=120)
        self.assertEqual(self.next_event()["ev"], "seq")
        self.unplug_and_back()
        out = self.virtual_output()
        self.assertEqual(self.buttons(out), [], "no click and no stuck right button")


class TrailPoints(EngineOnFakeMouse):
    """--points (B2): además de todas las pruebas de arriba (la raya no cambia la captura), los
    puntos salen solo durante el gesto, empiezan donde se pulsó y nunca llegan después de soltar."""
    EXTRA = ["--points"]
    SKIP = {"start", "point"}   # las pruebas heredadas no esperan puntos

    def events_until(self, kind, timeout=2.0):
        got = []
        while (ev := self.next_event(timeout, raw=True)) is not None:
            got.append(ev)
            if ev["ev"] == kind:
                break
        return got

    def test_points_follow_the_gesture_and_stop_at_release(self):
        self.fake.button(R, True)
        self.drag(dy=120)
        time.sleep(0.1)
        self.drag(dx=120)
        time.sleep(0.1)
        self.fake.button(R, False)
        got = self.events_until("end")
        points = [(e["x"], e["y"]) for e in got if e["ev"] == "point"]
        self.assertEqual(got[0]["ev"], "start")
        self.assertEqual(points[0], (100, 100), "the trail starts where the button went down")
        self.assertIn((100, 220), points)
        self.assertEqual(points[-1], (220, 220))
        self.assertEqual(got[-1]["ev"], "end")
        time.sleep(0.2)
        self.assertIsNone(self.next_event(0.2, raw=True), "no point after the release")

    def test_a_click_sends_no_points(self):
        self.fake.button(R, True)
        self.fake.button(R, False)
        self.assertEqual([e["ev"] for e in self.events_until("click")], ["click"])


class Probe(unittest.TestCase):
    """`--probe` (C5: «Detectar» en la ventana): escucha sin tomar y dice qué ratón se movió. Sin
    grab el ratón de pruebas mueve el cursor de verdad: por eso solo ±1 (jiggle), vuelve a su sitio."""

    def probe(self, seconds, jiggle, close_early):
        fake = FakeMouse()
        try:
            proc = subprocess.Popen([sys.executable, os.path.join(ROOT, "engine", "main.py"),
                                     "--probe", str(seconds), "--include-test"],
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            time.sleep(0.3)
            fake.jiggle(jiggle, step=0.004)
            if close_early:
                fake.close()
                fake = None
            out, err = proc.communicate(timeout=seconds + 5)
        finally:
            if fake:
                fake.close()
        return proc.returncode, out, err

    def test_the_mouse_that_moves_is_picked(self):
        code, out, err = self.probe(1.5, 0.8, close_early=False)
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["pick"]["name"], devices.TEST_NAME)

    def test_a_mouse_unplugged_while_listening_still_gives_an_answer(self):
        code, out, err = self.probe(2.0, 0.8, close_early=True)
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["pick"]["name"], devices.TEST_NAME)


class NoAccess(unittest.TestCase):
    """Sin acceso (ni la regla de bin/setup-access ni el grupo input) el motor lo dice claro: Detectar
    cuenta los ratones que no se dejan leer y --run sale con 4 sin abrir ni tomar nada."""

    def setUp(self):
        import contextlib, io
        import main as engine_main
        self.main, self.io, self.ctx = engine_main, io, contextlib
        self.real = devices.readable
        devices.readable = lambda d: False

    def tearDown(self):
        devices.readable = self.real

    def capture(self, fn, *args):
        buf = self.io.StringIO()
        with self.ctx.redirect_stdout(buf):
            code = fn(*args)
        return code, buf.getvalue()

    def test_detect_counts_the_mice_it_cannot_read(self):
        code, out = self.capture(self.main.cmd_probe, 0.1, False)
        res = json.loads(out)
        self.assertEqual(code, 1)
        self.assertIsNone(res["pick"])
        self.assertEqual(res["noAccess"], len(devices.physical_mice()))

    def test_run_stops_with_code_4_before_taking_anything(self):
        import argparse
        devices.readable = self.real     # FakeMouse espera a poder leerse
        fake = FakeMouse()
        devices.readable = lambda d: False
        try:
            time.sleep(0.3)
            args = argparse.Namespace(devices_json=json.dumps([{"name": devices.TEST_NAME, "phys": ""}]))
            code, out = self.capture(self.main.cmd_run, args)
        finally:
            fake.close()
        self.assertEqual(code, 4)
        self.assertIn("no access", out)
        self.assertIn("setup-access", out)


if __name__ == "__main__":
    unittest.main()
