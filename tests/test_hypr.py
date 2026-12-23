"""Ventana bajo el cursor (engine/hypr.py window_at), con el JSON de Hyprland 0.57. Sin Hyprland.
Correr: python3 -m unittest tests.test_hypr -v
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "engine"))
import hypr  # noqa: E402

# Hyprland 0.57: un workspace especial sin abrir llega sin `id`, y las ventanas minimizadas viven
# en `special:minimized`, también sin `id` (2026-12-23: tumbaba la consulta entera).
MONITORS = [{"activeWorkspace": {"id": 8, "name": "8"}, "specialWorkspace": {"address": "", "name": ""}}]


def client(cls, ws, at, size, **kw):
    return dict({"class": cls, "address": "0x" + cls, "workspace": ws, "at": at, "size": size,
                 "mapped": True, "hidden": False, "floating": True, "focusHistoryID": 1}, **kw)


class WindowAt(unittest.TestCase):
    def test_minimized_window_does_not_break_the_query(self):
        clients = [client("foot", {"name": "special:minimized"}, [0, 0], [500, 500], focusHistoryID=0),
                   client("google-chrome", {"id": 8, "name": "8"}, [0, 0], [500, 500])]
        w = hypr.window_at(100, 100, clients, MONITORS)
        self.assertEqual(w["class"], "google-chrome")

    def test_open_special_workspace_wins(self):
        mons = [{"activeWorkspace": {"id": 8, "name": "8"}, "specialWorkspace": {"name": "special:scratch"}}]
        clients = [client("google-chrome", {"id": 8, "name": "8"}, [0, 0], [500, 500], focusHistoryID=0),
                   client("foot", {"name": "special:scratch"}, [0, 0], [500, 500])]
        self.assertEqual(hypr.window_at(100, 100, clients, mons)["class"], "foot")

    def test_other_workspace_is_not_under_the_cursor(self):
        clients = [client("foot", {"id": 3, "name": "3"}, [0, 0], [500, 500])]
        self.assertIsNone(hypr.window_at(100, 100, clients, MONITORS))


if __name__ == "__main__":
    unittest.main()
