"""bin/prepare-storage: carpetas 700 y archivos 600, del usuario y sin enlaces; si no, falla (fail closed)."""
import os
import stat
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "bin", "prepare-storage")


def mode(path):
    return stat.S_IMODE(os.lstat(path).st_mode)


class PrepareStorageTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.conf = os.path.join(self.tmp.name, "config", "smg")
        self.state = os.path.join(self.tmp.name, "state", "smg")

    def tearDown(self):
        self.tmp.cleanup()

    def run_it(self):
        return subprocess.run(["sh", SCRIPT, self.conf, self.state], capture_output=True, text=True)

    def test_fresh_folders_are_created_private(self):
        r = self.run_it()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(mode(self.conf), 0o700)
        self.assertEqual(mode(self.state), 0o700)
        self.assertEqual(mode(os.path.join(self.conf, "settings.json")), 0o600)

    def test_open_folders_and_files_are_closed(self):
        os.makedirs(self.conf, mode=0o755)
        os.makedirs(self.state, mode=0o755)
        for p in (os.path.join(self.conf, "gestures.json"), os.path.join(self.state, "engine.log")):
            with open(p, "w") as f:
                f.write("{}")
            os.chmod(p, 0o644)
        r = self.run_it()
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(mode(self.conf), 0o700)
        self.assertEqual(mode(os.path.join(self.conf, "gestures.json")), 0o600)
        self.assertEqual(mode(os.path.join(self.state, "engine.log")), 0o600)

    def test_symlinked_folder_fails(self):
        real = os.path.join(self.tmp.name, "elsewhere")
        os.makedirs(real, mode=0o700)
        os.makedirs(os.path.dirname(self.conf))
        os.symlink(real, self.conf)
        r = self.run_it()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("symlink", r.stdout)

    def test_symlinked_settings_fail(self):
        os.makedirs(self.conf, mode=0o700)
        target = os.path.join(self.tmp.name, "other.json")
        with open(target, "w") as f:
            f.write("{}")
        os.symlink(target, os.path.join(self.conf, "settings.json"))
        r = self.run_it()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("settings.json is a symlink", r.stdout)

    def test_symlinked_gestures_fail(self):
        os.makedirs(self.conf, mode=0o700)
        os.symlink("/etc/hostname", os.path.join(self.conf, "gestures.json"))
        r = self.run_it()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("gestures.json is a symlink", r.stdout)

    def test_a_folder_in_place_of_settings_fails(self):
        os.makedirs(os.path.join(self.conf, "settings.json"))
        r = self.run_it()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("not your own regular file", r.stdout)


if __name__ == "__main__":
    unittest.main()
