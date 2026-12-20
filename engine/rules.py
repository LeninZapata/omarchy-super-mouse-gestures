"""Reglas de gestos: cargar gestures.json, validarlo, recargarlo y elegir la regla (ESQUEMA M3).

Formato y orden de elección → ../DATOS.md («gestures.json»). Una regla mala se ignora y se
avisa; nunca tumba el motor ni se lleva por delante a las demás.
"""

import json
import os
import re

SEQUENCE_RE = re.compile(r"^[UDLR]{1,10}$")

# Catálogo de acciones con nombre. El texto visible de cada id vive en i18n/ (action.<id>).
BUILTINS = {
    "window.minimize": ["omarchy-hyprland-window-minimize", "{address}"],
    "workspace.previous": ["hyprctl", "dispatch", 'hl.dsp.focus({ workspace = "r-1" })'],
    "workspace.next": ["hyprctl", "dispatch", 'hl.dsp.focus({ workspace = "r+1" })'],
}

DEFAULT_FILE = {
    "version": 1,
    "rules": [
        {"sequence": "D", "app": None, "action": {"builtin": "window.minimize"}},
        {"sequence": "L", "app": None, "action": {"builtin": "workspace.previous"}},
        {"sequence": "R", "app": None, "action": {"builtin": "workspace.next"}},
        {"sequence": "D", "app": "^com\\.mitchellh\\.ghostty$", "label": "Test: Ghostty rule",
         "action": {"argv": ["notify-send", "Super Mouse Gestures", "Ghostty rule: {class}"]}},
    ],
}


class Rule:
    def __init__(self, sequence, app, argv, builtin, label):
        self.sequence = sequence
        self.app = app              # regex compilada o None (= global)
        self.argv = argv            # lista de argumentos con marcadores {address} {class} {workspace}
        self.builtin = builtin      # id del catálogo o None
        self.label = label

    def command(self, context: dict) -> list:
        values = {k: str(context.get(k) or "") for k in ("address", "class", "workspace")}
        return [arg.format_map(_Missing(values)) for arg in self.argv]

    def describe(self) -> dict:
        """Lo que va en los eventos: el HUD traduce `match` si es un builtin, o usa `label`."""
        return {"match": self.builtin, "label": self.label or (None if self.builtin else self.argv[0])}


class _Missing(dict):
    """Un {marcador} desconocido se deja tal cual en vez de romper la regla."""

    def __missing__(self, key):
        return "{" + key + "}"


def parse_rule(raw, index: int):
    """dict de gestures.json → Rule, o lanza ValueError con el motivo (en inglés: va al log)."""
    if not isinstance(raw, dict):
        raise ValueError(f"rule {index}: not an object")
    seq = raw.get("sequence")
    if not isinstance(seq, str) or not SEQUENCE_RE.match(seq) or re.search(r"(.)\1", seq):
        raise ValueError(f"rule {index}: bad sequence {seq!r} (U/D/L/R, no letter twice in a row)")
    app = raw.get("app")
    if app is not None:
        if not isinstance(app, str):
            raise ValueError(f"rule {index}: app must be a regex string or null")
        try:
            app = re.compile(app)
        except re.error as e:
            raise ValueError(f"rule {index}: bad app regex: {e}") from None
    action = raw.get("action")
    kinds = [k for k in ("builtin", "argv", "shortcut") if isinstance(action, dict) and k in action]
    if len(kinds) != 1:
        raise ValueError(f"rule {index}: action needs exactly one of builtin, argv, shortcut")
    builtin = None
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
        raise ValueError(f"rule {index}: shortcut actions are not supported yet")
    label = raw.get("label")
    if label is not None and not isinstance(label, str):
        raise ValueError(f"rule {index}: label must be a string")
    return Rule(seq, app, argv, builtin, label)


def parse_file(data) -> tuple:
    """Contenido ya decodificado → (reglas válidas, errores)."""
    if not isinstance(data, dict) or not isinstance(data.get("rules"), list):
        return [], ["gestures.json: expected {\"version\": 1, \"rules\": [...]}"]
    rules, errors = [], []
    for i, raw in enumerate(data["rules"]):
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
        """Devuelve la lista de errores de la recarga (vacía si no cambió o todo valía)."""
        try:
            mtime = os.stat(self.path).st_mtime_ns
        except OSError as e:
            self.rules, self.mtime = [], None
            return [f"gestures.json: {e.strerror}"]
        if mtime == self.mtime:
            return []
        self.mtime = mtime
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError) as e:
            # Archivo roto mientras se edita: se quedan las reglas anteriores.
            return [f"gestures.json: {e}"]
        self.rules, errors = parse_file(data)
        return errors
