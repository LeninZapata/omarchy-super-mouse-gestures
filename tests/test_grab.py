"""El motor no toma un ratón con un botón pulsado (devices.grab_when_idle, fallo del 2026-12-21).

Si se toma con el derecho abajo, Hyprland vio la pulsación pero nunca la suelta: le queda pulsado y
ninguna app recibe más clics derechos. Aquí el ratón de pruebas está «tapado» por la propia prueba
(otro fd con EVIOCGRAB) mientras se pulsa y se suelta, así que Hyprland no ve ningún botón.
Correr: python3 -m unittest tests.test_grab -v   (desde la raíz del proyecto)
"""

import os
import sys
import threading
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "engine"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import devices  # noqa: E402
from fake_mouse import FakeMouse  # noqa: E402

R = devices.BTN_RIGHT


class GrabWhenIdle(unittest.TestCase):
    def setUp(self):
        self.fake = FakeMouse()
        self.fds = []
        self.shield = self.open()
        devices.grab(self.shield)          # Hyprland no ve nada de lo que sigue

    def tearDown(self):
        for fd in self.fds:
            try:
                devices.grab(fd, False)
            except OSError:
                pass
            os.close(fd)
        self.fake.close()

    def open(self):
        fd = os.open(self.fake.dev.path, os.O_RDONLY | os.O_NONBLOCK)
        self.fds.append(fd)
        return fd

    def press(self, down):
        self.fake.button(R, down)
        time.sleep(0.05)

    def test_buttons_down_reads_the_kernel_state(self):
        self.assertEqual(devices.buttons_down(self.shield), [])
        self.press(True)
        self.assertEqual(devices.buttons_down(self.shield), [R])
        self.press(False)
        self.assertEqual(devices.buttons_down(self.shield), [])

    def test_waits_for_the_release_before_grabbing(self):
        self.press(True)
        engine = self.open()

        def user():
            time.sleep(0.4)
            self.press(False)                       # se suelta aún tapado
            devices.grab(self.shield, False)        # y la prueba deja de taparlo

        threading.Thread(target=user, daemon=True).start()
        t0 = time.monotonic()
        held = devices.grab_when_idle(engine, timeout=3.0)
        self.assertEqual(held, [], "grabbed with a button down")
        self.assertGreaterEqual(time.monotonic() - t0, 0.4, "did not wait for the release")

    def test_gives_up_waiting_and_says_what_is_held(self):
        self.press(True)
        devices.grab(self.shield, False)            # botón abajo y nadie lo tapa
        engine = self.open()
        held = devices.grab_when_idle(engine, timeout=0.2)
        self.assertEqual(held, [R])
        self.press(False)                           # la suelta va al motor (tomado): Hyprland no la ve


if __name__ == "__main__":
    unittest.main()
