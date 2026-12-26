"""bin/setup-access: la regla udev `uaccess` (un ratón y /dev/uinput), sin root y sin tocar /etc."""
import contextlib
import importlib.machinery
import importlib.util
import io
import os
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "bin", "setup-access")


def load():
    loader = importlib.machinery.SourceFileLoader("setup_access", SCRIPT)
    spec = importlib.util.spec_from_loader("setup_access", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


sa = load()
InputDevice = sa.devices.InputDevice

# Los dos receptores iguales de Lenin (mismo nombre, puertos distintos) y otro ratón.
TWIN_A = InputDevice("Compx 2.4G Receiver Mouse", "event4", "usb-0000:07:00.4-1/input1", "")
TWIN_B = InputDevice("Compx 2.4G Receiver Mouse", "event9", "usb-0000:07:00.4-2/input1", "")
OTHER = InputDevice("2.4G Mouse", "event16", "usb-0000:01:00.0-8/input2", "")
MICE = [TWIN_A, TWIN_B, OTHER]


def ident(name="Compx 2.4G Receiver Mouse", phys="usb-0000:07:00.4-1/input1", uniq="",
          vendor="25a7", product="fa61"):
    return {"name": name, "phys": phys, "uniq": uniq, "vendor": vendor, "product": product, "event": "event4"}


def rules_of(text):
    return [l for l in text.splitlines() if l and not l.startswith("#")]


class RuleTest(unittest.TestCase):
    def test_uinput_and_one_mouse_only(self):
        rules = rules_of(sa.rule_text([ident()]))
        self.assertEqual(len(rules), 2)
        self.assertIn('KERNEL=="uinput"', rules[0])
        for part in ('ENV{ID_INPUT_MOUSE}=="1"', 'ENV{ID_INPUT_KEYBOARD}!="1"',
                     'ATTRS{name}=="Compx 2.4G Receiver Mouse"', 'ATTRS{phys}=="usb-0000:07:00.4-1/input1"',
                     'ATTRS{id/vendor}=="25a7"', 'ATTRS{id/product}=="fa61"'):
            self.assertIn(part, rules[1])
        for r in rules:
            self.assertIn('TAG+="uaccess"', r)
            self.assertNotIn("GROUP", r)
            self.assertNotIn("MODE", r)

    def test_bluetooth_serial_is_part_of_the_match(self):
        line = sa.rule_line(ident(phys="aa:bb:cc:dd:ee:ff", uniq="11:22:33:44:55:66"))
        self.assertIn('ATTRS{uniq}=="11:22:33:44:55:66"', line)

    def test_a_mouse_with_no_port_and_no_serial_is_refused(self):
        with self.assertRaises(ValueError):
            sa.rule_line(ident(phys="", uniq=""))

    def test_values_that_would_break_the_rule_are_refused(self):
        for bad in ['a"b', "a\\b", "a\nb", "", "x" * 200]:
            with self.assertRaises(ValueError, msg=repr(bad)):
                sa.rule_text([ident(name=bad)])
        with self.assertRaises(ValueError):
            sa.rule_text([ident(phys='usb"x')])

    def test_udev_wildcards_only_match_one_character(self):
        self.assertEqual(sa.udev_name("Mouse [USB] *x|y?"), "Mouse ?USB? ?x?y?")

    def test_names_are_read_back_for_remove(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "70.rules")
            with open(path, "w") as f:
                f.write(sa.rule_text([ident(name="Mouse A"), ident(name="Mouse [B]")]))
            self.assertEqual(sa.names_in_file(path), ["Mouse A", "Mouse [B]"])
            self.assertEqual(sa.names_in_file(os.path.join(tmp, "none")), [])

    @unittest.skipUnless(shutil.which("udevadm"), "no udevadm")
    def test_udev_accepts_the_rule(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "70-super-mouse-gestures.rules")
            with open(path, "w") as f:
                f.write(sa.rule_text([ident(), ident(name="Mouse [B]", uniq="11:22:33:44:55:66")]))
            r = subprocess.run(["udevadm", "verify", path], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


class ChoiceTest(unittest.TestCase):
    def test_a_name_shared_by_two_mice_asks_for_the_device(self):
        with self.assertRaises(ValueError) as cm:
            sa.by_names(MICE, ["Compx 2.4G Receiver Mouse"])
        self.assertIn("--device event4", str(cm.exception))
        self.assertIn("--device event9", str(cm.exception))

    def test_a_unique_name_or_a_device_picks_one_node(self):
        self.assertEqual(sa.by_names(MICE, ["2.4G Mouse"]), [OTHER])
        self.assertEqual(sa.by_events(MICE, ["event9"]), [TWIN_B])
        self.assertEqual(sa.by_events(MICE, ["/dev/input/event4"]), [TWIN_A])

    def test_a_mouse_that_is_not_connected_is_refused(self):
        with self.assertRaises(ValueError):
            sa.by_names(MICE, ["Nope"])
        with self.assertRaises(ValueError):
            sa.by_events(MICE, ["event99"])

    def test_a_device_that_types_keys_is_refused(self):
        with mock.patch.object(sa, "udev_props", return_value={"ID_INPUT_KEYBOARD": "1"}):
            with self.assertRaises(ValueError):
                sa.check_mouse(TWIN_A)
        with mock.patch.object(sa, "udev_props", return_value={"ID_INPUT_MOUSE": "1"}):
            sa.check_mouse(TWIN_A)


class WriteTest(unittest.TestCase):
    """main() como si fuera root, con los ratones falsos y sin ejecutar udevadm/setfacl/gpasswd."""

    def write(self, *args, env=None):
        calls = []
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(sa.os, "geteuid", return_value=0), \
                mock.patch.object(sa.devices, "physical_mice", return_value=MICE), \
                mock.patch.object(sa, "udev_props", return_value={}), \
                mock.patch.object(sa, "run", side_effect=lambda *a: calls.append(a)), \
                mock.patch.object(sa, "input_group_notice"), \
                mock.patch.dict(sa.os.environ, env or {"SUDO_UID": "1000"}), \
                contextlib.redirect_stdout(io.StringIO()):
            target = os.path.join(tmp, "70.rules")
            rc = sa.main([*args, "--rules-file", target])
            with open(target) as f:
                text = f.read()
        return rc, text, calls

    def test_only_the_chosen_twin_is_in_the_rule(self):
        rc, text, _ = self.write("--device", "event4")
        self.assertEqual(rc, 0)
        rules = rules_of(text)
        self.assertEqual(len(rules), 2)
        self.assertIn("usb-0000:07:00.4-1/input1", rules[1])
        self.assertNotIn("usb-0000:07:00.4-2/input1", text)

    def test_switching_mouse_drops_the_access_of_the_others(self):
        _, _, calls = self.write("--device", "event9")
        dropped = [c[-1] for c in calls if c[:2] == ("setfacl", "-x")]
        self.assertEqual(sorted(dropped), ["/dev/input/event16", "/dev/input/event4"])
        self.assertTrue(all(c[2] == "u:1000" for c in calls if c[:2] == ("setfacl", "-x")))

    def test_without_sudo_uid_no_acl_is_touched(self):
        _, _, calls = self.write("--device", "event9", env={"SUDO_UID": ""})
        self.assertFalse([c for c in calls if c[0] == "setfacl"])


class InputGroupTest(unittest.TestCase):
    def notice(self, leave, ask=False, answer="", primary=1000, members=("lenin",)):
        calls = []
        group = types.SimpleNamespace(gr_mem=list(members), gr_gid=97)
        user = types.SimpleNamespace(pw_gid=primary)
        out = io.StringIO()
        with mock.patch.object(sa.grp, "getgrnam", return_value=group), \
                mock.patch.object(sa.pwd, "getpwnam", return_value=user), \
                mock.patch.object(sa, "run", side_effect=lambda *a: calls.append(a)), \
                mock.patch("builtins.input", return_value=answer), \
                mock.patch.dict(sa.os.environ, {"SUDO_USER": "lenin"}), \
                contextlib.redirect_stdout(out):
            sa.input_group_notice(leave, ask)
        return calls, out.getvalue()

    def test_it_is_never_left_without_asking(self):
        calls, out = self.notice(leave=False)
        self.assertEqual(calls, [])
        self.assertIn("gpasswd -d lenin input", out)
        calls, _ = self.notice(leave=False, ask=True, answer="")
        self.assertEqual(calls, [])

    def test_it_is_left_when_asked_or_answered_yes(self):
        calls, _ = self.notice(leave=True)
        self.assertEqual(calls, [("gpasswd", "-d", "lenin", "input")])
        calls, _ = self.notice(leave=False, ask=True, answer="y")
        self.assertEqual(calls, [("gpasswd", "-d", "lenin", "input")])

    def test_not_a_member_says_nothing(self):
        calls, out = self.notice(leave=True, members=())
        self.assertEqual((calls, out), ([], ""))

    def test_a_primary_group_is_not_changed(self):
        calls, out = self.notice(leave=True, primary=97, members=())
        self.assertEqual(calls, [])
        self.assertIn("primary group", out)


class CliTest(unittest.TestCase):
    def test_print_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(sa.devices, "physical_mice", return_value=MICE), \
                mock.patch.object(sa, "udev_props", return_value={}), \
                mock.patch.object(sa.os, "geteuid", return_value=1000):
            target = os.path.join(tmp, "70.rules")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc = sa.main(["--print", "--device", "event9", "--rules-file", target])
            self.assertEqual(rc, 0)
            self.assertIn('ATTRS{phys}=="usb-0000:07:00.4-2/input1"', out.getvalue())
            self.assertFalse(os.path.exists(target))

    @unittest.skipIf(os.geteuid() == 0, "this checks the refusal without root")
    def test_without_sudo_nothing_is_written(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "70.rules")
            for args in (["--mouse", "Mouse A"], ["--remove"]):
                r = subprocess.run([sys.executable, "-I", SCRIPT, *args, "--rules-file", target],
                                   capture_output=True, text=True)
                self.assertNotEqual(r.returncode, 0)
                self.assertIn("sudo", r.stderr)
                self.assertFalse(os.path.exists(target))


if __name__ == "__main__":
    unittest.main()
