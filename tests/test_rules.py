"""Reglas (ESQUEMA M3.T1, M3.T2.S2, M3.T3, M8.T1.S1). Sin ratón: archivos temporales.
Correr: python3 -m unittest tests.test_rules -v
"""

import json
import os
import stat
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "engine"))
import rules  # noqa: E402

GHOSTTY = "com.mitchellh.ghostty"
# Las de fábrica + una regla de app (la de fábrica no trae ninguna: nada de pruebas en lo publicado).
SAMPLE = {"version": 1, "rules": rules.DEFAULT_FILE["rules"] + [
    {"sequence": "D", "app": "^com\\.mitchellh\\.ghostty$", "label": "Test: Ghostty rule",
     "action": {"argv": ["notify-send", "Super Mouse Gestures", "Ghostty rule: {class}"]}}]}


class ChooseTest(unittest.TestCase):
    def setUp(self):
        self.rules, self.errors = rules.parse_file(SAMPLE)

    def test_defaults_are_valid(self):
        self.assertEqual(self.errors, [])
        self.assertEqual(len(self.rules), 4)

    def test_app_rule_wins_over_global(self):
        r = rules.choose(self.rules, "D", GHOSTTY)
        self.assertEqual(r.label, "Test: Ghostty rule")
        self.assertEqual(r.command({"class": GHOSTTY}), ["notify-send", "Super Mouse Gestures", f"Ghostty rule: {GHOSTTY}"])

    def test_global_elsewhere(self):
        r = rules.choose(self.rules, "D", "google-chrome")
        self.assertEqual(r.builtin, "window.minimize")
        self.assertEqual(r.command({"address": "0xabc"}), ["omarchy-hyprland-window-minimize", "0xabc"])
        self.assertEqual(rules.choose(self.rules, "L", GHOSTTY).builtin, "workspace.previous")

    def test_no_combination(self):
        self.assertIsNone(rules.choose(self.rules, "DR", "google-chrome"))

    def test_first_matching_app_rule_wins(self):
        data = {"rules": [
            {"sequence": "U", "app": "chrome", "label": "first", "action": {"argv": ["true"]}},
            {"sequence": "U", "app": "google", "label": "second", "action": {"argv": ["true"]}},
        ]}
        rs, _ = rules.parse_file(data)
        self.assertEqual(rules.choose(rs, "U", "google-chrome").label, "first")

    def test_bad_rules_are_skipped_and_reported(self):
        data = {"rules": [
            {"sequence": "DD", "action": {"argv": ["true"]}},
            {"sequence": "X", "action": {"argv": ["true"]}},
            {"sequence": "D", "app": "(", "action": {"argv": ["true"]}},
            {"sequence": "D", "action": {"builtin": "nope"}},
            {"sequence": "D", "action": {"argv": []}},
            {"sequence": "D", "action": {"argv": ["a"], "builtin": "window.minimize"}},
            {"sequence": "D", "action": {"shortcut": "CTRL, T"}},
            "junk",
            {"sequence": "U", "action": {"builtin": "workspace.next"}},
        ]}
        rs, errors = rules.parse_file(data)
        self.assertEqual(len(errors), 8)
        self.assertEqual([r.sequence for r in rs], ["U"])

    def test_disabled_rule_is_ignored_without_error(self):
        rs, errors = rules.parse_file({"rules": [
            {"sequence": "D", "enabled": False, "action": {"builtin": "nope"}},
            {"sequence": "D", "enabled": "no", "action": {"builtin": "window.minimize"}},
            {"sequence": "U", "enabled": True, "action": {"builtin": "workspace.next"}},
        ]})
        self.assertEqual([r.sequence for r in rs], ["U"])
        self.assertEqual(len(errors), 1, "only the bad 'enabled' is an error")
        self.assertIn("enabled must be", errors[0])

    def test_passthrough_patterns(self):
        compiled, errors = rules.compile_passthrough(["^steam_app_", "(", 3])
        self.assertEqual(len(compiled), 1)
        self.assertEqual(len(errors), 2)
        self.assertTrue(rules.passes_through(compiled, "steam_app_570"))
        self.assertFalse(rules.passes_through(compiled, "google-chrome"))
        self.assertFalse(rules.passes_through(compiled, ""))

    def test_app_ignores_case(self):
        # D1: una app con dos .desktop (google-chrome / Google-chrome) es la misma.
        rs, _ = rules.parse_file({"rules": [{"sequence": "U", "app": "^google-chrome$", "action": {"shortcut": "CTRL + T"}}]})
        self.assertIs(rules.choose(rs, "U", "Google-chrome"), rs[0])
        compiled, _ = rules.compile_passthrough(["^Steam$"])
        self.assertTrue(rules.passes_through(compiled, "steam"))

    def test_unknown_placeholder_is_kept(self):
        rs, _ = rules.parse_file({"rules": [{"sequence": "D", "action": {"argv": ["echo", "{nope}", "{class}"]}}]})
        self.assertEqual(rs[0].command({"class": "x"}), ["echo", "{nope}", "x"])


class ShortcutTest(unittest.TestCase):
    """Acción `shortcut` (B1): teclas a la ventana bajo el cursor por `hyprctl eval`."""

    def rule(self, text):
        rs, errors = rules.parse_file({"rules": [{"sequence": "DR", "app": None, "action": {"shortcut": text}}]})
        return rs[0] if rs else errors

    def test_modifiers_in_fixed_order(self):
        self.assertEqual(rules.parse_shortcut("shift + ctrl + Tab"), ("CTRL SHIFT", "Tab"))
        self.assertEqual(rules.parse_shortcut("F5"), ("", "F5"))

    def test_bad_shortcuts_are_rejected(self):
        for bad in ["", "CTRL +", "CTRL + CTRL + T", "HYPER + T", "CTRL + SHIFT", 'CTRL + "T', "CTRL, T", 5]:
            with self.assertRaises(ValueError, msg=bad):
                rules.parse_shortcut(bad)

    def test_press_and_release_in_the_window_under_the_cursor(self):
        argv = self.rule("CTRL + T").command({"address": "0x55c9"})
        self.assertEqual(argv[:2], ["hyprctl", "eval"])
        self.assertEqual(argv[2].count('mods = "CTRL", key = "T"'), 2)
        self.assertIn('state = "down", window = "address:0x55c9"', argv[2])
        self.assertIn('state = "up", window = "address:0x55c9"', argv[2])
        self.assertIn("timeout = 50", argv[2])

    def test_no_window_known_goes_to_the_focused_one(self):
        lua = self.rule("CTRL + T").command({"address": ""})[2]
        self.assertNotIn("window =", lua)
        # Una dirección rara nunca entra en el Lua.
        self.assertNotIn("window =", self.rule("CTRL + T").command({"address": '0x1" }) os.exit() --'})[2])

    def test_label_falls_back_to_the_keys(self):
        self.assertEqual(self.rule("ctrl + shift + t").describe(), {"match": None, "label": "CTRL + SHIFT + t"})


class RuleSetTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "conf", "gestures.json")
        self.rs = rules.RuleSet(self.path)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, data, mode=0o600):
        with open(self.path, "w") as f:
            f.write(data if isinstance(data, str) else json.dumps(data))
        os.chmod(self.path, mode)
        os.utime(self.path, ns=(time.time_ns(), time.time_ns()))

    def test_default_file_is_private(self):
        self.rs.ensure_default()
        self.assertEqual(stat.S_IMODE(os.stat(self.path).st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(os.stat(os.path.dirname(self.path)).st_mode), 0o700)
        self.assertEqual(self.rs.maybe_reload(), [])
        self.assertEqual(len(self.rs.rules), len(rules.DEFAULT_FILE["rules"]))

    def test_existing_file_is_not_overwritten(self):
        os.makedirs(os.path.dirname(self.path), mode=0o700)
        self.write({"rules": []})
        self.rs.ensure_default()
        self.assertEqual(self.rs.maybe_reload(), [])
        self.assertEqual(self.rs.rules, [])

    def test_reload_only_when_changed(self):
        self.rs.ensure_default()
        self.rs.maybe_reload()
        first = self.rs.rules
        self.rs.maybe_reload()
        self.assertIs(self.rs.rules, first, "unchanged file is not re-read")
        time.sleep(0.01)
        self.write({"rules": [{"sequence": "UD", "action": {"argv": ["true"]}}]})
        self.rs.maybe_reload()
        self.assertEqual([r.sequence for r in self.rs.rules], ["UD"])

    def test_broken_json_keeps_previous_rules(self):
        self.rs.ensure_default()
        self.rs.maybe_reload()
        time.sleep(0.01)
        self.write("{ not json")
        errors = self.rs.maybe_reload()
        self.assertEqual(len(errors), 1)
        self.assertEqual(len(self.rs.rules), len(rules.DEFAULT_FILE["rules"]))


    # Las reglas lanzan órdenes: solo de un archivo normal, del usuario y privado, en una carpeta
    # suya y privada. Si no, el motor se queda SIN reglas (fail closed), no con las de antes.
    def loaded_defaults(self):
        self.rs.ensure_default()
        self.assertEqual(self.rs.maybe_reload(), [])
        self.assertTrue(self.rs.rules)

    def assert_refused(self, why):
        errors = self.rs.maybe_reload()
        self.assertEqual(len(errors), 1)
        self.assertIn("not loaded", errors[0])
        self.assertIn(why, errors[0])
        self.assertEqual(self.rs.rules, [], "nothing stays loaded")

    def test_file_readable_by_others_is_refused(self):
        self.loaded_defaults()
        os.chmod(self.path, 0o644)
        self.assert_refused("600")

    def test_open_folder_is_refused(self):
        self.loaded_defaults()
        os.chmod(os.path.dirname(self.path), 0o755)
        self.assert_refused("700")

    def test_symlinked_file_is_refused(self):
        self.loaded_defaults()
        real = os.path.join(self.tmp.name, "elsewhere.json")
        os.rename(self.path, real)
        os.symlink(real, self.path)
        self.assert_refused("symlink")

    def test_symlinked_folder_is_refused(self):
        self.loaded_defaults()
        conf = os.path.dirname(self.path)
        os.rename(conf, conf + "-real")
        os.symlink(conf + "-real", conf)
        self.assert_refused("real directory")

    def test_fixed_file_loads_again(self):
        self.loaded_defaults()
        os.chmod(self.path, 0o640)
        self.assert_refused("600")
        os.chmod(self.path, 0o600)
        self.assertEqual(self.rs.maybe_reload(), [])
        self.assertEqual(len(self.rs.rules), len(rules.DEFAULT_FILE["rules"]))


if __name__ == "__main__":
    unittest.main()
