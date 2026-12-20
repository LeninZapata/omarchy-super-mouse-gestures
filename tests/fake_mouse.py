#!/usr/bin/env python3
"""Ratón de pruebas («SMG test mouse») por uinput, para que Claude pruebe el motor sin tocar
el ratón de Lenin (PLAN.md §1 Accesos, ESQUEMA M8.T1.S2).

Ojo: mientras NADIE lo tome con EVIOCGRAB, Hyprland también lo ve y mueve el cursor. Por eso
`jiggle` mueve +1/-1 (el cursor vuelve a su sitio) y las pruebas del motor lo usan tomado.

Uso suelto: python3 tests/fake_mouse.py jiggle SECONDS
"""

import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "engine"))
import devices  # noqa: E402


class FakeMouse(devices.UInputMouse):
    def __init__(self):
        super().__init__(devices.TEST_NAME)
        self.dev = devices.wait_for(devices.TEST_NAME)
        if self.dev is None:
            self.close()
            raise RuntimeError("test mouse did not appear in /proc/bus/input/devices")

    def move(self, dx: int = 0, dy: int = 0):
        if dx:
            self.emit(devices.EV_REL, devices.REL_X, dx)
        if dy:
            self.emit(devices.EV_REL, devices.REL_Y, dy)
        self.syn()

    def button(self, code: int, down: bool):
        self.emit(devices.EV_KEY, code, 1 if down else 0, syn=True)

    def jiggle(self, seconds: float, step: float = 0.02):
        end = time.monotonic() + seconds
        sign = 1
        while time.monotonic() < end:
            self.move(dx=sign)
            sign = -sign
            time.sleep(step)


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "jiggle":
        m = FakeMouse()
        try:
            m.jiggle(float(sys.argv[2]) if len(sys.argv) > 2 else 3.0)
        finally:
            m.close()
    else:
        print(__doc__)
