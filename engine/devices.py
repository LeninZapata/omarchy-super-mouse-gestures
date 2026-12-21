"""Ratones del kernel: descubrirlos (y, en cortes siguientes, tomarlos y clonarlos).

Solo biblioteca estándar: se lee /proc/bus/input/devices y /dev/input/event*
directamente, sin python-evdev (PLAN.md §1.2).
"""

import fcntl
import os
import struct
import time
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
TEST_VIRTUAL_NAME = "SMG test virtual"   # el virtual del motor en pruebas (nunca el del real)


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


# ---------------------------------------------------------------------------
# Eventos crudos y uinput (ioctl directos; valores de linux/input.h y linux/uinput.h)
# ---------------------------------------------------------------------------
EV_SYN = 0x00
EV_MSC = 0x04
SYN_REPORT = 0
BTN_LEFT, BTN_MIDDLE, BTN_SIDE, BTN_EXTRA = 0x110, 0x112, 0x113, 0x114
REL_HWHEEL, REL_WHEEL, REL_WHEEL_HI_RES, REL_HWHEEL_HI_RES = 0x06, 0x08, 0x0B, 0x0C

# struct input_event en 64 bits: timeval (2 long) + u16 type + u16 code + s32 value.
EVENT_FMT = "llHHi"
EVENT_SIZE = struct.calcsize(EVENT_FMT)

EVIOCGRAB = 0x40044590          # _IOW('E', 0x90, int)
KEY_BYTES = 0x300 // 8          # (KEY_MAX + 1) / 8
EVIOCGKEY = (2 << 30) | (KEY_BYTES << 16) | (ord("E") << 8) | 0x18   # _IOC(READ, 'E', 0x18, len)
MOUSE_BUTTONS = range(0x110, 0x118)   # BTN_LEFT … BTN_TASK
UI_SET_EVBIT = 0x40045564       # _IOW('U', 100, int)
UI_SET_KEYBIT = 0x40045565
UI_SET_RELBIT = 0x40045566
UI_DEV_SETUP = 0x405C5503       # _IOW('U', 3, struct uinput_setup) — 92 bytes
UI_DEV_CREATE = 0x5501
UI_DEV_DESTROY = 0x5502
BUS_VIRTUAL = 0x06

MOUSE_KEYS = (BTN_LEFT, BTN_RIGHT, BTN_MIDDLE, BTN_SIDE, BTN_EXTRA)
MOUSE_RELS = (REL_X, REL_Y, REL_WHEEL, REL_HWHEEL, REL_WHEEL_HI_RES, REL_HWHEEL_HI_RES)


def unpack_events(data: bytes):
    """Bytes leídos de /dev/input/eventN → lista de (type, code, value)."""
    out = []
    for off in range(0, len(data) - EVENT_SIZE + 1, EVENT_SIZE):
        _, _, etype, code, value = struct.unpack_from(EVENT_FMT, data, off)
        out.append((etype, code, value))
    return out


class UInputMouse:
    """Un ratón virtual por /dev/uinput. Lo usan el motor (su salida) y los tests (el falso)."""

    def __init__(self, name: str, keys=MOUSE_KEYS, rels=MOUSE_RELS):
        self.name = name
        self.fd = os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK)
        try:
            fcntl.ioctl(self.fd, UI_SET_EVBIT, EV_KEY)
            fcntl.ioctl(self.fd, UI_SET_EVBIT, EV_REL)
            for k in keys:
                fcntl.ioctl(self.fd, UI_SET_KEYBIT, k)
            for r in rels:
                fcntl.ioctl(self.fd, UI_SET_RELBIT, r)
            setup = struct.pack("HHHH80sI", BUS_VIRTUAL, 0x1, 0x1, 1, name.encode()[:79], 0)
            fcntl.ioctl(self.fd, UI_DEV_SETUP, setup)
            fcntl.ioctl(self.fd, UI_DEV_CREATE)
        except OSError:
            os.close(self.fd)
            raise

    def emit(self, etype: int, code: int, value: int, syn: bool = False):
        os.write(self.fd, struct.pack(EVENT_FMT, 0, 0, etype, code, value))
        if syn:
            self.syn()

    def syn(self):
        os.write(self.fd, struct.pack(EVENT_FMT, 0, 0, EV_SYN, SYN_REPORT, 0))

    def close(self):
        if self.fd >= 0:
            try:
                fcntl.ioctl(self.fd, UI_DEV_DESTROY)
            finally:
                os.close(self.fd)
                self.fd = -1


def wait_for(name: str, timeout: float = 3.0):
    """Espera a que un dispositivo recién creado aparezca en /proc y su nodo sea legible."""
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        for dev in read_devices():
            if dev.name == name and readable(dev):
                return dev
        time.sleep(0.05)
    return None


def select_devices(wanted: list) -> list:
    """Los ratones de `settings.devices` ({name, phys}) que existen ahora. phys vacío = cualquiera
    con ese nombre. Nunca devuelve un ratón que no esté pedido (CLAUDE.md: solo el elegido); por
    eso el de pruebas puede salir aquí: solo si se le nombra."""
    chosen = []
    for dev in physical_mice(include_test=True):
        for w in wanted or []:
            if not isinstance(w, dict) or w.get("name") != dev.name:
                continue
            if w.get("phys") and w["phys"] != dev.phys:
                continue
            chosen.append(dev)
            break
    return chosen


def grab(fd: int, on: bool = True) -> None:
    """EVIOCGRAB: mientras dura, los eventos de ese ratón solo llegan a este fd (Hyprland deja
    de verlo). El kernel lo suelta solo si el proceso muere: por eso no hay botón «tragado»."""
    fcntl.ioctl(fd, EVIOCGRAB, 1 if on else 0)


def buttons_down(fd: int) -> list:
    """EVIOCGKEY: botones del ratón que el kernel tiene pulsados AHORA (sin leer eventos)."""
    buf = bytearray(KEY_BYTES)
    fcntl.ioctl(fd, EVIOCGKEY, buf)
    return [c for c in MOUSE_BUTTONS if buf[c // 8] >> (c % 8) & 1]


def grab_when_idle(fd: int, timeout: float = 5.0, poll: float = 0.02) -> list:
    """Toma el ratón solo con todos sus botones sueltos. Si se toma con uno pulsado, Hyprland vio la
    pulsación pero la suelta llega solo a nosotros: el botón le queda pulsado para siempre y, si era el
    derecho, ninguna app vuelve a recibir un clic derecho (pasó el 2026-12-21: Keyboard Lock desbloquea
    al PULSAR el 5.º clic y reanuda los gestos con el dedo aún abajo). Tras tomarlo se mira otra vez, por
    si se pulsó en medio. EBUSY (otro lo tiene tomado un instante) también se reintenta.
    Al pasar `timeout` lo toma igual y devuelve los botones que seguían pulsados (para avisar)."""
    end = time.monotonic() + timeout
    while True:
        late = time.monotonic() >= end
        if not late and buttons_down(fd):
            time.sleep(poll)
            continue
        try:
            grab(fd)
        except OSError as e:
            if e.errno != 16 or late:   # 16 = EBUSY
                raise
            time.sleep(poll)
            continue
        held = buttons_down(fd)
        if not held or late:
            return held
        grab(fd, False)


def capabilities(devs: list) -> tuple:
    """Unión de botones y ejes de los ratones tomados, para que el virtual sea su clon."""
    keys, rels = set(), set()
    for d in devs:
        k, r = d.bits.get("KEY", 0), d.bits.get("REL", 0)
        keys.update(c for c in range(k.bit_length()) if (k >> c) & 1)
        rels.update(c for c in range(r.bit_length()) if (r >> c) & 1)
    keys.add(BTN_RIGHT)
    return sorted(keys), sorted(rels)
