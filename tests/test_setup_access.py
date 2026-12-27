"""bin/setup-access: la regla udev `uaccess` (un ratón y /dev/uinput), sin root y sin tocar /etc."""
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import re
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
EV4 = "/dev/input/event4"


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
    """main() como si fuera root, con los ratones falsos y sin ejecutar udevadm/setfacl/gpasswd.
    Solo se quita un ACL que la regla anterior apuntó como suyo (0.5.4) y de su UID (0.5.5), y solo se apunta
    el cambio exacto de logind al usuario activo (0.5.6, quinto reparo de #19514)."""

    def run_main(self, *args, old=None, acl=None, seat=(1000,), active=None, during=None, tagged=(), env=None):
        """old = texto de la regla que ya había; acl = {ruta: UIDs con entrada ACL}, se modifica como lo
        haría el sistema; seat = UIDs a los que logind da acceso al recargar udev (quien está en la sesión
        activa, no quien ejecuta sudo); active = lo que dice loginctl (por defecto, el primero de seat);
        during = {ruta: UIDs} que algo AJENO da en ese mismo momento (otra regla, un setfacl);
        tagged = rutas que otra regla marca `uaccess` (antes y después)."""
        acl = {} if acl is None else acl
        active = (seat[0] if seat else None) if active is None else active
        revoked = []

        def entries(path):
            uids = acl.get(path, set())
            base = {"user::rw-", "group::rw-", "other::---"} | {f"user:{u}:rw-" for u in uids}
            return frozenset(base | ({"mask::rw-"} if uids else set()))

        def run(*a):
            if a[:2] == ("setfacl", "-x"):
                uid = int(a[2].removeprefix("u:"))
                revoked.append((a[3], uid))
                acl.get(a[3], set()).discard(uid)

        def ours():
            if not os.path.exists(target):
                return set()
            with open(target) as f:
                text = f.read()
            nodes = {"/dev/uinput"} if "uinput" in text else set()
            return nodes | {d.path for d in MICE if f'ATTRS{{phys}}=="{d.phys}"' in text}

        def retrigger(devs):
            for path in ours():
                acl.setdefault(path, set()).update(seat)
            for path, uids in (during or {}).items():
                acl.setdefault(path, set()).update(uids)

        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(sa.os, "geteuid", return_value=0), \
                mock.patch.object(sa.devices, "physical_mice", return_value=MICE), \
                mock.patch.object(sa, "udev_props", return_value={}), \
                mock.patch.object(sa, "sysattr", return_value=""), \
                mock.patch.object(sa, "acl_entries", side_effect=entries), \
                mock.patch.object(sa, "seat_of", return_value="seat0"), \
                mock.patch.object(sa, "active_uid", return_value=active), \
                mock.patch.object(sa, "still_tagged", side_effect=lambda p: p in tagged or p in ours()), \
                mock.patch.object(sa, "run", side_effect=run), \
                mock.patch.object(sa, "retrigger", side_effect=retrigger), \
                mock.patch.object(sa, "input_group_notice"), \
                mock.patch.dict(sa.os.environ, env or {"SUDO_UID": "1000"}), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            target = os.path.join(tmp, "70.rules")
            if old is not None:
                with open(target, "w") as f:
                    f.write(old)
            rc = sa.main([*args, "--rules-file", target])
            text = ""
            if os.path.exists(target):
                with open(target) as f:
                    text = f.read()
        return rc, text, sorted(revoked), out.getvalue()

    def records(self, text):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "r")
            with open(path, "w") as f:
                f.write(text)
            devs, uinput = sa.granted_in_file(path)
        return [d.get("granted_uids") for d in devs], uinput and uinput.get("granted_uids")

    def v055(self, text):
        """La misma regla como la escribía la 0.5.5: con UID, sin la marca `proof`."""
        out = []
        for line in text.splitlines():
            if line.startswith(("# smg-device: ", "# smg-uinput: ")):
                head, data = line.split(": ", 1)
                data = json.loads(data)
                data.pop("proof", None)
                line = head + ": " + json.dumps(data, sort_keys=True)
            out.append(line)
        return "\n".join(out) + "\n"

    def v054(self, text, pre="false"):
        """La misma regla como la escribía la 0.5.4: sin UID ni `proof`, con `preexisting_acl`."""
        return re.sub(r'"granted_uids": \[[^\]]*\]', f'"preexisting_acl": {pre}', self.v055(text))

    def test_only_the_chosen_twin_is_in_the_rule(self):
        rc, text, _, _ = self.run_main("--device", "event4")
        self.assertEqual(rc, 0)
        rules = rules_of(text)
        self.assertEqual(len(rules), 2)
        self.assertIn("usb-0000:07:00.4-1/input1", rules[1])
        self.assertNotIn("usb-0000:07:00.4-2/input1", text)

    def test_the_rule_records_who_received_access(self):
        _, text, _, _ = self.run_main("--device", "event4")
        self.assertEqual(self.records(text), ([[1000]], [1000]))

    def test_who_had_access_before_is_not_recorded(self):
        _, text, _, _ = self.run_main("--device", "event4", acl={"/dev/uinput": {1000}, EV4: {1001}})
        self.assertEqual(self.records(text), ([[1000]], []))

    def test_the_active_user_is_recorded_not_the_one_running_sudo(self):
        _, text, _, _ = self.run_main("--device", "event4", seat=(1000,), env={"SUDO_UID": "1001"})
        self.assertEqual(self.records(text), ([[1000]], [1000]))

    def test_a_first_rule_takes_nothing_away(self):
        _, _, revoked, _ = self.run_main("--device", "event9", acl={EV4: {1000}})
        self.assertEqual(revoked, [])

    def test_switching_takes_away_only_what_the_old_rule_gave(self):
        acl = {"/dev/input/event16": {1000}}
        old = self.run_main("--device", "event4", acl=acl)[1]
        _, text, revoked, _ = self.run_main("--device", "event9", old=old, acl=acl)
        self.assertEqual(revoked, [(EV4, 1000)])
        self.assertEqual(acl["/dev/input/event16"], {1000})
        self.assertEqual(self.records(text), ([[1000]], [1000]))    # uinput sigue apuntado

    def test_another_admin_removes_the_recorded_user_and_keeps_their_own(self):
        """El caso del cuarto reparo: 1000 recibió el acceso; 1001 (con su propio ACL) quita la regla."""
        acl = {EV4: {1001}, "/dev/uinput": {1001}}
        old = self.run_main("--device", "event4", acl=acl)[1]
        self.assertEqual(acl[EV4], {1000, 1001})
        for args in (["--remove"], ["--device", "event9"]):
            now = {k: set(v) for k, v in acl.items()}
            _, _, revoked, out = self.run_main(*args, old=old, acl=now, seat=(1001,), env={"SUDO_UID": "1001"})
            self.assertIn((EV4, 1000), revoked)
            self.assertNotIn(1001, [uid for _, uid in revoked])
            self.assertEqual(now[EV4], {1001})
            self.assertIn(f"Left access to {EV4} for user id 1001", out)

    def test_removing_without_sudo_uid_still_uses_the_record(self):
        acl = {}
        old = self.run_main("--device", "event4", acl=acl)[1]
        _, _, revoked, _ = self.run_main("--remove", old=old, acl=acl, env={"SUDO_UID": ""})
        self.assertEqual(revoked, [(EV4, 1000), ("/dev/uinput", 1000)])

    def test_an_acl_that_was_there_before_is_kept(self):
        acl = {EV4: {1000}}
        old = self.run_main("--device", "event4", acl=acl)[1]
        _, _, revoked, out = self.run_main("--device", "event9", old=old, acl=acl)
        self.assertEqual(revoked, [])
        self.assertIn(EV4, out)

    def test_a_node_another_rule_still_grants_is_kept(self):
        acl = {}
        old = self.run_main("--device", "event4", acl=acl)[1]
        _, _, revoked, _ = self.run_main("--device", "event9", old=old, acl=acl, tagged={EV4})
        self.assertEqual(revoked, [])

    def test_rewriting_the_same_mouse_keeps_its_record(self):
        acl = {}
        old = self.run_main("--device", "event4", acl=acl)[1]
        _, text, _, _ = self.run_main("--device", "event4", old=old, acl=acl)
        self.assertEqual(self.records(text), ([[1000]], [1000]))

    def test_a_grant_that_ended_is_dropped_from_the_record(self):
        acl = {}
        old = self.run_main("--device", "event4", acl=acl)[1]
        acl[EV4] = set()                                             # la sesión de 1000 dejó el puesto
        _, text, _, _ = self.run_main("--device", "event4", old=old, acl=acl, seat=(1002,))
        self.assertEqual(self.records(text)[0], [[1002]])

    def test_a_rule_from_0_5_4_has_no_uid_and_takes_nothing_away(self):
        for args in (["--device", "event9"], ["--remove"]):
            acl = {}
            old = self.v054(self.run_main("--device", "event4", acl=acl)[1])
            self.assertNotIn("granted_uids\"", old)
            _, _, revoked, out = self.run_main(*args, old=old, acl=acl)
            self.assertEqual(revoked, [])
            self.assertEqual(acl[EV4], {1000})
            self.assertIn("did not record which user", out)

    def test_upgrading_a_0_5_4_rule_does_not_claim_its_access(self):
        acl = {}
        old = self.v054(self.run_main("--device", "event4", acl=acl)[1])
        _, text, revoked, out = self.run_main("--device", "event4", old=old, acl=acl)
        self.assertEqual((self.records(text), revoked), (([[]], []), []))
        self.assertIn("did not record which user", out)

    def test_a_rule_from_0_5_5_is_not_trusted(self):
        """El caso del sexto reparo: la 0.5.5 pudo apuntar como suyo un ACL ajeno (aquí 1001, que entró
        durante la recarga); sin la marca `proof` ese registro no quita nada ni se hereda."""
        for args in (["--device", "event9"], ["--remove"]):
            acl = {EV4: {1001}}
            old = self.v055(self.run_main("--device", "event4", acl=acl)[1])
            old = old.replace('"granted_uids": [1000]', '"granted_uids": [1000, 1001]')
            self.assertNotIn("proof", old)
            _, _, revoked, out = self.run_main(*args, old=old, acl=acl)
            self.assertEqual(revoked, [])
            self.assertEqual(acl[EV4], {1000, 1001})
            self.assertIn("did not record which user", out)

    def test_rewriting_a_0_5_5_rule_does_not_carry_its_uids(self):
        acl = {}
        old = self.v055(self.run_main("--device", "event4", acl=acl)[1])
        _, text, revoked, _ = self.run_main("--device", "event4", old=old, acl=acl)
        self.assertEqual((self.records(text), revoked), (([[]], []), []))
        self.assertIn('"proof": "logind-exact"', text)

    def test_every_record_says_how_it_was_proven(self):
        _, text, _, _ = self.run_main("--device", "event4")
        recs = [l for l in text.splitlines() if l.startswith("# smg-")]
        self.assertEqual(len(recs), 2)
        for line in recs:
            self.assertEqual(json.loads(line.split(": ", 1)[1])["proof"], sa.PROOF)

    def test_a_rule_from_0_5_3_takes_nothing_away(self):
        acl = {}
        legacy = "\n".join(l for l in self.run_main("--device", "event4", acl=acl)[1].splitlines()
                            if not l.startswith("# smg-")) + "\n"
        _, _, revoked, out = self.run_main("--device", "event9", old=legacy, acl=acl)
        self.assertEqual(revoked, [])
        self.assertIn("did not record which user", out)

    def test_an_acl_added_by_something_else_during_the_reload_is_not_claimed(self):
        """El caso del quinto reparo: mientras udev recarga, otro da acceso a 1001 en el mismo ratón."""
        acl = {}
        _, old, _, out = self.run_main("--device", "event4", acl=acl, during={EV4: {1001}})
        self.assertEqual(self.records(old), ([[]], [1000]))
        self.assertIn(f"Access to {EV4} changed while the rule was applied", out)
        _, _, revoked, _ = self.run_main("--remove", old=old, acl=acl)
        self.assertEqual(revoked, [("/dev/uinput", 1000)])
        self.assertEqual(acl[EV4], {1000, 1001})

    def test_only_the_active_session_user_is_claimed(self):
        _, text, _, _ = self.run_main("--device", "event4", seat=(1000,), active=1001)
        self.assertEqual(self.records(text), ([[]], []))
        _, text, _, _ = self.run_main("--device", "event4", seat=(1000,), active=0)
        self.assertEqual(self.records(text), ([[]], []))

    def test_a_node_another_rule_already_granted_is_not_claimed(self):
        acl = {}
        _, old, _, _ = self.run_main("--device", "event4", acl=acl, tagged={EV4})
        self.assertEqual(self.records(old), ([[]], [1000]))
        _, _, revoked, _ = self.run_main("--remove", old=old, acl=acl)
        self.assertEqual(revoked, [("/dev/uinput", 1000)])

    def test_a_uid_list_that_is_not_one_counts_as_unknown(self):
        for bad in (None, "1000", ["1000"], [True], [0], [-1], [1000, None]):
            self.assertIsNone(sa.granted_uids({"granted_uids": bad}), bad)
        self.assertIsNone(sa.granted_uids(None))
        self.assertEqual(sa.granted_uids({"granted_uids": [], "proof": sa.PROOF}), set())
        self.assertEqual(sa.granted_uids({"granted_uids": [1000], "proof": sa.PROOF}), {1000})
        for proof in (None, "", "snapshot", 1):
            self.assertIsNone(sa.granted_uids({"granted_uids": [1000], "proof": proof}), proof)
        self.assertIsNone(sa.granted_uids({"granted_uids": [1000]}))

    def test_remove_takes_away_only_what_it_gave(self):
        acl = {}
        old = self.run_main("--device", "event4", acl=acl)[1]
        rc, text, revoked, _ = self.run_main("--remove", old=old, acl=acl)
        self.assertEqual((rc, text), (0, ""))
        self.assertEqual(revoked, [(EV4, 1000), ("/dev/uinput", 1000)])

    def test_remove_keeps_uinput_when_another_rule_grants_it(self):
        acl = {}
        old = self.run_main("--device", "event4", acl=acl)[1]
        _, _, revoked, _ = self.run_main("--remove", old=old, acl=acl, tagged={"/dev/uinput"})
        self.assertEqual(revoked, [(EV4, 1000)])


class AclProbeTest(unittest.TestCase):
    def fake(self, rc=0, out=""):
        return mock.patch.object(sa.subprocess, "run",
                                 return_value=types.SimpleNamespace(returncode=rc, stdout=out))

    def test_uids_are_read_from_getfacl(self):
        with self.fake(out="user::rw-\nuser:1000:rw-\nuser:1001:r--\t#effective:r--\ngroup::rw-\n"):
            self.assertEqual(sa.acl_uids(EV4), {1000, 1001})
        with self.fake(out="user::rw-\ngroup::rw-\n"):
            self.assertEqual(sa.acl_uids(EV4), set())

    def test_an_unreadable_acl_records_and_takes_nothing(self):
        with self.fake(rc=1):
            self.assertIsNone(sa.acl_uids(EV4))
        with mock.patch.object(sa.subprocess, "run", side_effect=OSError):
            self.assertIsNone(sa.acl_uids(EV4))
        self.assertEqual(sa.seat_grant(None, frozenset({"user:1000:rw-"}), 1000), set())
        self.assertEqual(sa.seat_grant(frozenset(), None, 1000), set())
        with mock.patch.object(sa, "acl_uids", return_value=None), mock.patch.object(sa, "run") as run:
            self.assertEqual(sa.revoke_ours([(EV4, {1000})]), [(EV4, None)])
            run.assert_not_called()

    def test_only_the_exact_logind_change_counts_as_a_grant(self):
        base = frozenset({"user::rw-", "group::rw-", "other::---"})
        grant = base | {"user:1000:rw-", "mask::rw-"}
        self.assertEqual(sa.seat_grant(base, grant, 1000), {1000})
        self.assertEqual(sa.seat_grant(base | {"user:7:r--", "mask::r--"},
                                       base | {"user:7:r--", "user:1000:rw-", "mask::rw-"}, 1000), {1000})
        for after in (grant | {"user:1001:rw-"},              # otro UID a la vez
                      grant | {"group:5:rw-"},                # otra entrada a la vez
                      base | {"user:1001:rw-", "mask::rw-"}):  # solo otro UID
            self.assertEqual(sa.seat_grant(base, after, 1000), set(), after)
        self.assertEqual(sa.seat_grant(base | {"user:1000:r--", "mask::r--"}, grant, 1000), set())
        self.assertEqual(sa.seat_grant(base, base - {"other::---"} | {"user:1000:rw-"}, 1000), set())
        self.assertEqual(sa.seat_grant(base, grant, None), set())

    def test_the_active_uid_comes_from_loginctl(self):
        answers = {"show-seat": "3\n", "show-session": "1000\n"}
        fake = lambda argv, **kw: types.SimpleNamespace(returncode=0, stdout=answers[argv[1]])
        with mock.patch.object(sa.subprocess, "run", side_effect=fake):
            self.assertEqual(sa.active_uid("seat0"), 1000)
        for seat_out, user_out in (("", "1000"), ("3", ""), ("3", "0"), ("3", "x")):
            answers = {"show-seat": seat_out, "show-session": user_out}
            with mock.patch.object(sa.subprocess, "run", side_effect=fake):
                self.assertIsNone(sa.active_uid("seat0"), (seat_out, user_out))
        with mock.patch.object(sa.subprocess, "run", side_effect=OSError):
            self.assertIsNone(sa.active_uid("seat0"))
        with self.fake(out="DEVNAME=/dev/uinput\nID_SEAT=seat1\n"):
            self.assertEqual(sa.seat_of("/dev/uinput"), "seat1")
        with self.fake(out="DEVNAME=/dev/uinput\n"):
            self.assertEqual(sa.seat_of("/dev/uinput"), "seat0")

    def test_still_tagged_reads_current_tags(self):
        with self.fake(out="DEVNAME=/dev/uinput\nCURRENT_TAGS=:seat:uaccess:\n"):
            self.assertTrue(sa.still_tagged("/dev/uinput"))
        with self.fake(out="DEVNAME=/dev/uinput\nCURRENT_TAGS=:seat:\n"):
            self.assertFalse(sa.still_tagged("/dev/uinput"))
        with self.fake(rc=1):
            self.assertTrue(sa.still_tagged("/dev/uinput"))

    @unittest.skipUnless(shutil.which("setfacl") and shutil.which("getfacl"), "no acl tools")
    def test_real_acls_only_the_recorded_uid_goes(self):
        with tempfile.NamedTemporaryFile(dir=ROOT) as f:
            if subprocess.run(["setfacl", "-m", "u:1234:rw,u:1235:rw", f.name], capture_output=True).returncode:
                self.skipTest("this filesystem has no ACLs")
            self.assertEqual(sa.acl_uids(f.name), {1234, 1235})
            with mock.patch.object(sa, "still_tagged", return_value=False):
                self.assertEqual(sa.revoke_ours([(f.name, {1234})]), [(f.name, {1235})])
            self.assertEqual(sa.acl_uids(f.name), {1235})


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
