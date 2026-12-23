"""Hablar con Hyprland por su socket (sin lanzar hyprctl: es más rápido y no bloquea el bucle
del ratón más de unos milisegundos) y ejecutar acciones sin shell."""

import json
import os
import socket
import subprocess
import sys
import time


def socket_path() -> str:
    runtime = os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
    sig = os.environ.get("HYPRLAND_INSTANCE_SIGNATURE", "")
    return os.path.join(runtime, "hypr", sig, ".socket.sock")


def query(command: str, timeout: float = 1.0):
    """Una orden de solo lectura con salida JSON (`cursorpos`, `clients`, `monitors`)."""
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
        s.settimeout(timeout)
        s.connect(socket_path())
        s.sendall(f"j/{command}".encode())
        chunks = []
        while chunk := s.recv(65536):
            chunks.append(chunk)
    return json.loads(b"".join(chunks) or b"null")


def _contains(client: dict, x: int, y: int) -> bool:
    cx, cy = client["at"]
    w, h = client["size"]
    return cx <= x < cx + w and cy <= y < cy + h


def _ws_key(ws: dict):
    """Clave de un workspace. Hyprland 0.57 no da `id` a los especiales (`special:minimized`,
    donde van las ventanas minimizadas): con `["id"]` la consulta entera fallaba tras minimizar
    algo y el gesto perdía la app y la ventana (la acción caía en la ventana con foco)."""
    ws = ws or {}
    return ws["id"] if ws.get("id") is not None else ws.get("name") or None


def window_at(x: int, y: int, clients: list, monitors: list):
    """La ventana visible bajo el punto. Hyprland no da el orden de apilado, así que se
    aproxima: workspace especial abierto > pantalla completa > flotante/fijada > mosaico, y a
    igualdad la de foco más reciente (focusHistoryID menor)."""
    visible = set()
    special = set()
    for m in monitors:
        visible.add(_ws_key(m.get("activeWorkspace")))
        if _ws_key(m.get("specialWorkspace")):
            special.add(_ws_key(m["specialWorkspace"]))
    best, best_key = None, None
    for c in clients:
        ws = _ws_key(c.get("workspace"))
        if ws is None or not c.get("mapped") or c.get("hidden") or (ws not in visible and ws not in special):
            continue
        if not _contains(c, x, y):
            continue
        key = (ws in special, bool(c.get("fullscreen")), bool(c.get("floating") or c.get("pinned")),
               -c.get("focusHistoryID", 1 << 30))
        if best_key is None or key > best_key:
            best, best_key = c, key
    return best


def context_at_cursor() -> dict:
    """Lo que el motor guarda al pulsar el derecho: dónde estaba el cursor y qué ventana había
    debajo. Si Hyprland no responde, el gesto sigue (solo sin regla por app ni address).

    Se reintenta una vez: en la prueba en vivo (A7) la consulta falló justo después de
    minimizar, con Hyprland ocupado en la animación. El motivo queda en engine.log."""
    for attempt in (1, 2):
        try:
            pos = query("cursorpos")
            win = window_at(pos["x"], pos["y"], query("clients"), query("monitors"))
            break
        except (OSError, ValueError, KeyError, TypeError) as e:
            print(time.strftime("%H:%M:%S ") + f"hyprland query failed (attempt {attempt}): "
                  f"{type(e).__name__}: {e}", file=sys.stderr, flush=True)
    else:
        return {"x": None, "y": None, "address": "", "class": "", "workspace": ""}
    return {
        "x": pos["x"], "y": pos["y"],
        "address": win["address"] if win else "",
        "class": win["class"] if win else "",
        "workspace": str(_ws_key(win.get("workspace")) or "") if win else "",
    }


def run_argv(argv: list) -> None:
    """Lanza sin shell y sin esperar: una acción lenta no puede congelar el ratón."""
    subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)
