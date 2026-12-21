"""engine/apps.py (D2): la lista de apps instaladas sale de los .desktop, sin las ocultas, con la
class de su ventana, y una sola vez por class sin mayúsculas."""
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "engine"))
import apps  # noqa: E402


def write(folder, name, body):
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, name), "w") as f:
        f.write(body)


class AppsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.user = os.path.join(self.tmp.name, "user", "applications")
        self.system = os.path.join(self.tmp.name, "sys", "applications")
        write(self.system, "google-chrome.desktop", "[Desktop Entry]\nType=Application\nName=Google Chrome\nName[es]=Chrome ES\nStartupWMClass=Google-chrome\n")
        write(self.system, "com.google.Chrome.desktop", "[Desktop Entry]\nName=Google Chrome\nStartupWMClass=google-chrome\n")
        write(self.system, "steam.desktop", "[Desktop Entry]\nName=Steam\n[Desktop Action x]\nName=Other\nStartupWMClass=nope\n")
        write(self.system, "hidden.desktop", "[Desktop Entry]\nName=Hidden\nNoDisplay=true\n")
        write(self.system, "link.desktop", "[Desktop Entry]\nType=Link\nName=A link\n")
        write(self.system, "noname.desktop", "[Desktop Entry]\nStartupWMClass=x\n")
        write(self.system, "readme.txt", "not a desktop file")
        write(self.system, "obsidian.desktop", "[Desktop Entry]\nName=Obsidian (system)\n")
        write(self.user, "obsidian.desktop", "[Desktop Entry]\nName=Obsidian\nStartupWMClass=md.obsidian.Obsidian\n")

    def tearDown(self):
        self.tmp.cleanup()

    def test_list(self):
        got = apps.list_apps([self.user, self.system, os.path.join(self.tmp.name, "missing")])
        self.assertEqual([a["name"] for a in got], ["Google Chrome", "Obsidian", "Steam"])
        by_name = {a["name"]: a["class"] for a in got}
        self.assertEqual(by_name["Steam"], "steam", "no StartupWMClass: the file name")
        self.assertEqual(by_name["Obsidian"], "md.obsidian.Obsidian", "the user's file hides the system one")
        self.assertEqual(by_name["Google Chrome"].lower(), "google-chrome", "two spellings, one app")

    def test_xdg_dirs(self):
        dirs = apps.data_dirs({"HOME": "/h", "XDG_DATA_DIRS": "/a:/b"})
        self.assertEqual(dirs, ["/h/.local/share/applications", "/a/applications", "/b/applications"])

    def test_cli_prints_json(self):
        env = dict(os.environ, XDG_DATA_HOME=os.path.dirname(self.user), XDG_DATA_DIRS=os.path.dirname(self.system))
        r = subprocess.run([sys.executable, os.path.join(ROOT, "engine", "main.py"), "--apps"],
                           capture_output=True, text=True, env=env, timeout=10)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('"class": "steam"', r.stdout)


if __name__ == "__main__":
    unittest.main()
