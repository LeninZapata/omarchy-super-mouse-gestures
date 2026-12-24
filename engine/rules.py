"""Reglas de gestos: cargar gestures.json, validarlo, recargarlo y elegir la regla (ESQUEMA M3).

Formato y orden de elección → ../DATOS.md («gestures.json»). Una regla mala se ignora y se
avisa; nunca tumba el motor ni se lleva por delante a las demás.
"""

import errno
import json
import os
import re
import stat

SEQUENCE_RE = re.compile(r"^[UDLR9713]{1,10}$")   # 9↗ 7↖ 3↘ 1↙ (diagonales, C3b)

# Catálogo de acciones con nombre. El texto visible de cada id vive en i18n/ (action.<id>).
BUILTINS = {
    "window.minimize": ["omarchy-hyprland-window-minimize", "{address}"],
    "workspace.previous": ["hyprctl", "dispatch", 'hl.dsp.focus({ workspace = "r-1" })'],
    "workspace.next": ["hyprctl", "dispatch", 'hl.dsp.focus({ workspace = "r+1" })'],
}

# Atajo de teclado: «CTRL + SHIFT + TAB». Modificadores de Hyprland + una tecla (nombre xkb: T, F5,
# TAB, END, Page_Up…). Solo letras, cifras y _ en la tecla: va dentro de una cadena Lua.
MODIFIERS = ("SUPER", "CTRL", "ALT", "SHIFT")   # orden fijo, el habitual al leerlo
KEY_RE = re.compile(r"^[A-Za-z0-9_]{1,24}$")
KEY_UP_MS = 50   # soltar a los 50 ms, como Omarchy (clipboard.lua): send_shortcut a veces deja teclas pegadas


def parse_shortcut(text):
    """«CTRL + T» → ("CTRL", "T"), o ValueError. Los modificadores en orden fijo, sin repetir."""
    if not isinstance(text, str):
        raise ValueError("shortcut must be a string like \"CTRL + T\"")
    parts = [p.strip() for p in text.split("+")]
    if not parts or not all(parts):
        raise ValueError(f"bad shortcut {text!r}")
    key, mods = parts[-1], [p.upper() for p in parts[:-1]]
    if key.upper() in MODIFIERS or not KEY_RE.match(key):
        raise ValueError(f"bad shortcut key {key!r}")
    if any(m not in MODIFIERS for m in mods) or len(set(mods)) != len(mods):
        raise ValueError(f"bad shortcut modifiers in {text!r} (SUPER, CTRL, ALT, SHIFT)")
    return " ".join(m for m in MODIFIERS if m in mods), key


def shortcut_lua(mods: str, key: str, address: str) -> str:
    """Pulsar y soltar el atajo en la ventana `address` (o en la del foco si no se sabe cuál)."""
    target = f', window = "address:{address}"' if re.match(r"^0x[0-9a-fA-F]+$", address or "") else ""
    press = f'{{ mods = "{mods}", key = "{key}", state = "%s"{target} }}'
    return (f'hl.dispatch(hl.dsp.send_key_state({press % "down"})) '
            f'hl.timer(function() hl.dispatch(hl.dsp.send_key_state({press % "up"})) end, '
            f'{{ timeout = {KEY_UP_MS}, type = "oneshot" }})')


DEFAULT_FILE = {
    "version": 1,
    "rules": [
        {"sequence": "D", "app": None, "action": {"builtin": "window.minimize"}},
        {"sequence": "L", "app": None, "action": {"builtin": "workspace.previous"}},
        {"sequence": "R", "app": None, "action": {"builtin": "workspace.next"}},
    ],
}


class Rule:
    def __init__(self, sequence, app, argv, builtin, label, shortcut=None):
        self.sequence = sequence
        self.app = app              # regex compilada o None (= global)
        self.argv = argv            # lista de argumentos con marcadores {address} {class} {workspace}
        self.builtin = builtin      # id del catálogo o None
        self.label = label
        self.shortcut = shortcut    # (mods, key) o None

    def command(self, context: dict) -> list:
        if self.shortcut:
            # El Lua se arma aquí y no con marcadores: sus llaves chocarían con str.format.
            return ["hyprctl", "eval", shortcut_lua(*self.shortcut, str(context.get("address") or ""))]
        values = {k: str(context.get(k) or "") for k in ("address", "class", "workspace")}
        return [arg.format_map(_Missing(values)) for arg in self.argv]

    def describe(self) -> dict:
        """Lo que va en los eventos: el HUD usa `label` si viene (la descripción, D4); si no, traduce `match`."""
        if self.shortcut:
            fallback = " + ".join(self.shortcut[0].split() + [self.shortcut[1]])
        else:
            fallback = None if self.builtin else self.argv[0]
        return {"match": self.builtin, "label": self.label or fallback}


class _Missing(dict):
    """Un {marcador} desconocido se deja tal cual en vez de romper la regla."""

    def __missing__(self, key):
        return "{" + key + "}"


def parse_rule(raw, index: int):
    """dict de gestures.json → Rule, o lanza ValueError con el motivo (en inglés: va al log)."""
    if not isinstance(raw, dict):
        raise ValueError(f"rule {index}: not an object")
    if raw.get("enabled", True) not in (True, False):
        raise ValueError(f"rule {index}: enabled must be true or false")
    seq = raw.get("sequence")
    if not isinstance(seq, str) or not SEQUENCE_RE.match(seq) or re.search(r"(.)\1", seq):
        raise ValueError(f"rule {index}: bad sequence {seq!r} (U/D/L/R or 9/7/3/1, no letter twice in a row)")
    app = raw.get("app")
    if app is not None:
        if not isinstance(app, str):
            raise ValueError(f"rule {index}: app must be a regex string or null")
        try:
            # D1: sin distinguir mayúsculas (una app trae a veces dos .desktop: google-chrome y Google-chrome).
            app = re.compile(app, re.IGNORECASE)
        except re.error as e:
            raise ValueError(f"rule {index}: bad app regex: {e}") from None
    action = raw.get("action")
    kinds = [k for k in ("builtin", "argv", "shortcut") if isinstance(action, dict) and k in action]
    if len(kinds) != 1:
        raise ValueError(f"rule {index}: action needs exactly one of builtin, argv, shortcut")
    builtin = shortcut = None
    if kinds[0] == "builtin":
        builtin = action["builtin"]
        if builtin not in BUILTINS:
            raise ValueError(f"rule {index}: unknown builtin {builtin!r}")
        argv = list(BUILTINS[builtin])
    elif kinds[0] == "argv":
        argv = action["argv"]
        if not (isinstance(argv, list) and argv and all(isinstance(a, str) and a for a in argv)):
            raise ValueError(f"rule {index}: argv must be a non-empty list of strings")
    else:
        try:
            shortcut = parse_shortcut(action["shortcut"])
        except ValueError as e:
            raise ValueError(f"rule {index}: {e}") from None
        argv = ["hyprctl", "eval"]
    label = raw.get("label")
    if label is not None and not isinstance(label, str):
        raise ValueError(f"rule {index}: label must be a string")
    return Rule(seq, app, argv, builtin, label, shortcut)


def parse_file(data) -> tuple:
    """Contenido ya decodificado → (reglas válidas, errores)."""
    if not isinstance(data, dict) or not isinstance(data.get("rules"), list):
        return [], ["gestures.json: expected {\"version\": 1, \"rules\": [...]}"]
    rules, errors = [], []
    for i, raw in enumerate(data["rules"]):
        if isinstance(raw, dict) and raw.get("enabled") is False:
            continue   # apagada sin borrarla (M3.T1.S4): ni se valida ni cuenta
        try:
            rule = parse_rule(raw, i)
        except ValueError as e:
            errors.append(str(e))
            continue
        rules.append(rule)
    return rules, errors


def choose(rules: list, sequence: str, window_class: str):
    """La regla de la app (primera que case con la class) gana; si no, la global; si no, None."""
    same = [r for r in rules if r.sequence == sequence]
    for r in same:
        if r.app is not None and window_class and r.app.search(window_class):
            return r
    return next((r for r in same if r.app is None), None)


def compile_passthrough(patterns) -> tuple:
    """settings.passthroughApps → (regex válidas, errores). Una mala se salta y se avisa."""
    compiled, errors = [], []
    for i, p in enumerate(patterns if isinstance(patterns, list) else []):
        try:
            if not isinstance(p, str) or not p:
                raise re.error("not a non-empty string")
            compiled.append(re.compile(p, re.IGNORECASE))   # D1, como la app de las reglas
        except re.error as e:
            errors.append(f"passthroughApps {i}: bad regex {p!r}: {e}")
    return compiled, errors


def passes_through(compiled: list, window_class: str) -> bool:
    return bool(window_class) and any(r.search(window_class) for r in compiled)


class RuleSet:
    """gestures.json en disco. Se relee solo si cambió su fecha de modificación (al pulsar)."""

    def __init__(self, path: str):
        self.path = path
        self.mtime = None
        self.rules = []

    def ensure_default(self) -> None:
        folder = os.path.dirname(self.path)
        os.makedirs(folder, mode=0o700, exist_ok=True)
        if os.path.exists(self.path):
            return
        fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(DEFAULT_FILE, f, indent=2)
            f.write("\n")

    def maybe_reload(self) -> list:
        """Devuelve la lista de errores de la recarga (vacía si no cambió o todo valía).
        Las reglas lanzan órdenes: solo se cargan de un archivo normal del usuario, privado y en una
        carpeta suya y privada. Si no, se quedan SIN reglas (fail closed), no con las de antes."""
        problem = folder_problem(os.path.dirname(self.path) or ".")
        fd = None
        if not problem:
            try:
                fd = os.open(self.path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            except OSError as e:
                problem = "it is a symlink" if e.errno == errno.ELOOP else e.strerror
        if fd is not None:
            st = os.fstat(fd)
            problem = file_problem(st)
        if problem:
            if fd is not None:
                os.close(fd)
            self.rules, self.mtime = [], None
            return [f"gestures.json not loaded: {problem}"]
        if st.st_mtime_ns == self.mtime:
            os.close(fd)
            return []
        self.mtime = st.st_mtime_ns
        try:
            with os.fdopen(fd, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError) as e:
            # Archivo roto mientras se edita: se quedan las reglas anteriores.
            return [f"gestures.json: {e}"]
        self.rules, errors = parse_file(data)
        return errors


def folder_problem(folder: str):
    """None si la carpeta es un directorio de verdad (no un enlace), del usuario y solo suyo (700)."""
    try:
        st = os.lstat(folder)
    except OSError as e:
        return f"its folder: {e.strerror}"
    if not stat.S_ISDIR(st.st_mode):
        return "its folder is not a real directory"
    if st.st_uid != os.getuid() or st.st_mode & 0o077:
        return "its folder must be yours and private (mode 700)"
    return None


def file_problem(st):
    """None si el archivo es normal, del usuario y solo suyo (600)."""
    if not stat.S_ISREG(st.st_mode):
        return "it is not a regular file"
    if st.st_uid != os.getuid() or st.st_mode & 0o077:
        return "it must be yours and private (mode 600)"
    return None
