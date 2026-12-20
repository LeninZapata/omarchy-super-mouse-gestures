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


class ChooseTest(unittest.TestCase):
    def setUp(self):
        self.rules, self.errors = rules.parse_file(rules.DEFAULT_FILE)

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

    def test_unknown_placeholder_is_kept(self):
        rs, _ = rules.parse_file({"rules": [{"sequence": "D", "action": {"argv": ["echo", "{nope}", "{class}"]}}]})
        self.assertEqual(rs[0].command({"class": "x"}), ["echo", "{nope}", "x"])


class RuleSetTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "conf", "gestures.json")
        self.rs = rules.RuleSet(self.path)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, data):
        with open(self.path, "w") as f:
            f.write(data if isinstance(data, str) else json.dumps(data))
        os.utime(self.path, ns=(time.time_ns(), time.time_ns()))

    def test_default_file_is_private(self):
        self.rs.ensure_default()
        self.assertEqual(stat.S_IMODE(os.stat(self.path).st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(os.stat(os.path.dirname(self.path)).st_mode), 0o700)
        self.assertEqual(self.rs.maybe_reload(), [])
        self.assertEqual(len(self.rs.rules), 4)

    def test_existing_file_is_not_overwritten(self):
        os.makedirs(os.path.dirname(self.path))
        self.write({"rules": []})
        self.rs.ensure_default()
        self.rs.maybe_reload()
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
        self.assertEqual(len(self.rs.rules), 4)


if __name__ == "__main__":
    unittest.main()
