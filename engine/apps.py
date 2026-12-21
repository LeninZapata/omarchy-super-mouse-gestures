"""Apps instaladas para elegir la app de una regla (M7.T2.S1, corte D2).

Se leen los `.desktop` de las carpetas `applications` de XDG (la del usuario primero: un archivo
con el mismo nombre en ella tapa al del sistema). De cada uno: `Name` y la `class` de su ventana,
que es `StartupWMClass` o, si no lo trae, el nombre del archivo sin `.desktop`. Las ocultas
(`NoDisplay`, `Hidden`) no salen. Una app con dos `.desktop` que solo cambian de mayúsculas
(google-chrome / Google-chrome) sale una vez: el motor casa la app sin mayúsculas (D1).
Solo lee archivos; no ejecuta nada.
"""

import os

MAX_FILES = 2000          # tope por si una carpeta trae miles
MAX_BYTES = 64 * 1024     # un .desktop normal ocupa 1-10 KB


def data_dirs(env=None) -> list:
    env = os.environ if env is None else env
    home = env.get("XDG_DATA_HOME") or os.path.join(env.get("HOME", ""), ".local", "share")
    rest = (env.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":")
    return [os.path.join(d, "applications") for d in [home] + rest if d]


def read_entry(path: str):
    """El grupo [Desktop Entry] de un .desktop → dict de claves sin traducir; None si no se lee."""
    try:
        with open(path, "rb") as f:
            text = f.read(MAX_BYTES).decode("utf-8", "replace")
    except OSError:
        return None
    entry, inside = {}, False
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("["):
            if inside:
                break
            inside = line == "[Desktop Entry]"
        elif inside and "=" in line and not line.startswith("#"):
            key, value = line.split("=", 1)
            key = key.strip()
            if "[" not in key:            # Name[es]=… no: el nombre sin traducir, como el resto
                entry.setdefault(key, value.strip())
    return entry


def list_apps(dirs=None) -> list:
    """[{name, class}] ordenadas por nombre, una por class (sin mayúsculas)."""
    seen_ids, by_class = set(), {}
    count = 0
    for folder in data_dirs() if dirs is None else dirs:
        try:
            names = sorted(os.listdir(folder))
        except OSError:
            continue
        for fname in names:
            if not fname.endswith(".desktop") or fname in seen_ids:
                continue
            seen_ids.add(fname)               # la carpeta anterior (la del usuario) manda
            count += 1
            if count > MAX_FILES:
                break
            e = read_entry(os.path.join(folder, fname))
            if not e or e.get("Type", "Application") != "Application":
                continue
            if e.get("NoDisplay", "").lower() == "true" or e.get("Hidden", "").lower() == "true":
                continue
            name = e.get("Name", "")[:80]
            wm_class = (e.get("StartupWMClass") or fname[: -len(".desktop")])[:120]
            if not name or not wm_class:
                continue
            by_class.setdefault(wm_class.lower(), {"name": name, "class": wm_class})
    return sorted(by_class.values(), key=lambda a: (a["name"].casefold(), a["class"]))
