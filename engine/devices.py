"""Ratones del kernel: descubrirlos (y, en cortes siguientes, tomarlos y clonarlos).

Solo biblioteca estándar: se lee /proc/bus/input/devices y /dev/input/event*
directamente, sin python-evdev (PLAN.md §1.2).
"""

import os
from dataclasses import dataclass, field

PROC_DEVICES = "/proc/bus/input/devices"

# Códigos del kernel (linux/input-event-codes.h) que hacen falta para reconocer un ratón.
EV_KEY = 0x01
EV_REL = 0x02
BTN_RIGHT = 0x111
REL_X = 0x00
REL_Y = 0x01

# Nombre del ratón virtual del motor y del ratón de pruebas: nunca son candidatos.
VIRTUAL_NAME = "Super Mouse Gestures virtual mouse"
TEST_NAME = "SMG test mouse"


@dataclass
class InputDevice:
    """Una entrada de /proc/bus/input/devices, reducida a lo que usa el motor."""

    name: str
    event: str  # p. ej. "event4" → /dev/input/event4
    phys: str
    sysfs: str
    bits: dict = field(default_factory=dict)  # "EV"/"KEY"/"REL" → int con el mapa de bits

    @property
    def path(self) -> str:
        return "/dev/input/" + self.event

    def has(self, kind: str, code: int) -> bool:
        return bool((self.bits.get(kind, 0) >> code) & 1)

    @property
    def is_virtual(self) -> bool:
        # Lo creado por uinput (ydotoold, el virtual del motor, el de pruebas) cuelga de
        # /devices/virtual: tomarlo sería capturar nuestra propia salida.
        return "/devices/virtual/" in self.sysfs

    @property
    def is_mouse(self) -> bool:
        return (self.has("EV", EV_REL) and self.has("EV", EV_KEY)
                and self.has("KEY", BTN_RIGHT)
                and self.has("REL", REL_X) and self.has("REL", REL_Y))


def _parse_bitmap(text: str) -> int:
    """«1f0000 0 0 0 0» → entero. Cada palabra es un long del kernel (64 bits), la más
    significativa primero."""
    value = 0
    for word in text.split():
        value = (value << 64) | int(word, 16)
    return value


def parse_proc(text: str) -> list:
    """Convierte el contenido de /proc/bus/input/devices en InputDevice (los que tienen eventN)."""
    devices = []
    for block in text.strip().split("\n\n"):
        name = phys = sysfs = event = ""
        bits = {}
        for line in block.splitlines():
            tag, _, rest = line.partition(": ")
            if tag == "N":
                name = rest.partition("=")[2].strip('"')
            elif tag == "P":
                phys = rest.partition("=")[2]
            elif tag == "S":
                sysfs = rest.partition("=")[2]
            elif tag == "H":
                event = next((h for h in rest.partition("=")[2].split() if h.startswith("event")), "")
            elif tag == "B":
                kind, _, bitmap = rest.partition("=")
                bits[kind] = _parse_bitmap(bitmap)
        if event:
            devices.append(InputDevice(name, event, phys, sysfs, bits))
    return devices


def read_devices() -> list:
    with open(PROC_DEVICES, encoding="utf-8", errors="replace") as f:
        return parse_proc(f.read())


def physical_mice(include_test: bool = False) -> list:
    """Ratones reales con botón derecho. El de pruebas (virtual) solo si se pide: los
    tests lo usan como si fuera físico."""
    found = []
    for dev in read_devices():
        if not dev.is_mouse:
            continue
        if dev.is_virtual and not (include_test and dev.name == TEST_NAME):
            continue
        found.append(dev)
    return found


def readable(dev: InputDevice) -> bool:
    return os.access(dev.path, os.R_OK)
