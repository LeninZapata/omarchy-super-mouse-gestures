"""bin/setup-access: la regla udev `uaccess` (un ratón y /dev/uinput), sin root y sin tocar /etc."""
import importlib.machinery
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "bin", "setup-access")


def load():
    loader = importlib.machinery.SourceFileLoader("setup_access", SCRIPT)
    spec = importlib.util.spec_from_loader("setup_access", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


sa = load()


class RuleTest(unittest.TestCase):
    def test_uinput_and_one_mouse_only(self):
        text = sa.rule_text(["Compx 2.4G Receiver Mouse"])
        rules = [l for l in text.splitlines() if l and not l.startswith("#")]
        self.assertEqual(len(rules), 2)
        self.assertIn('KERNEL=="uinput"', rules[0])
        self.assertIn('ENV{ID_INPUT_MOUSE}=="1"', rules[1])
        self.assertIn('ATTRS{name}=="Compx 2.4G Receiver Mouse"', rules[1])
        for r in rules:
            self.assertIn('TAG+="uaccess"', r)
            self.assertNotIn("GROUP", r)
            self.assertNotIn("MODE", r)

    def test_names_that_would_break_the_rule_are_refused(self):
        for bad in ['a"b', "a\\b", "a\nb", "", "x" * 200]:
            with self.assertRaises(ValueError, msg=repr(bad)):
                sa.rule_text([bad])

    def test_udev_wildcards_only_match_one_character(self):
        self.assertEqual(sa.udev_name("Mouse [USB] *x|y?"), "Mouse ?USB? ?x?y?")

    def test_names_are_read_back_for_remove(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "70.rules")
            with open(path, "w") as f:
                f.write(sa.rule_text(["Mouse A", "Mouse [B]"]))
            self.assertEqual(sa.names_in_file(path), ["Mouse A", "Mouse [B]"])
            self.assertEqual(sa.names_in_file(os.path.join(tmp, "none")), [])

    @unittest.skipUnless(shutil.which("udevadm"), "no udevadm")
    def test_udev_accepts_the_rule(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "70-super-mouse-gestures.rules")
            with open(path, "w") as f:
                f.write(sa.rule_text(["Compx 2.4G Receiver Mouse", "Mouse [B]"]))
            r = subprocess.run(["udevadm", "verify", path], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


@unittest.skipIf(os.geteuid() == 0, "these check the refusal without root")
class CliTest(unittest.TestCase):
    def cli(self, *args):
        return subprocess.run([sys.executable, "-I", SCRIPT, *args], capture_output=True, text=True)

    def test_print_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "70.rules")
            r = self.cli("--print", "--mouse", "Mouse A", "--rules-file", target)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn('ATTRS{name}=="Mouse A"', r.stdout)
            self.assertFalse(os.path.exists(target))

    def test_without_sudo_nothing_is_written(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "70.rules")
            r = self.cli("--mouse", "Mouse A", "--rules-file", target)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("sudo", r.stderr)
            self.assertFalse(os.path.exists(target))
            r = self.cli("--remove", "--rules-file", target)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("sudo", r.stderr)


if __name__ == "__main__":
    unittest.main()
