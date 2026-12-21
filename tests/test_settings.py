"""Settings.js (QML, ES5 puro) probado con node: defectos, rangos, withValue y engineArgs."""
import os
import shutil
import subprocess
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SCRIPT = r"""
const fs = require('fs'), a = require('assert');
const S = new Function(fs.readFileSync(process.argv[1], 'utf8').replace('.pragma library', '') +
  ';return {normalize, withValue, engineArgs, showsKeys, showsTrail, step, toggledApps, EDITABLE, RANGES}')();
let s = S.normalize({enabled: true, devices: [{name: 'x'}], passthroughApps: ['^a$', 5, '']});
a.equal(s.hudScale, 100);
a.deepEqual(s.passthroughApps, ['^a$']);
a.equal(S.withValue(s, 'hudScale', 150).hudScale, 150);
a.equal(S.withValue(s, 'hudScale', 999).hudScale, 100, 'out of range goes back to the default');
a.equal(S.withValue(s, 'hudStyle', 'both').hudStyle, 'both');
a.equal(S.withValue(s, 'hudStyle', 'rainbow').hudStyle, 'keys');
const args = (st) => S.engineArgs(S.withValue(s, 'hudStyle', st), '/g');
a.ok(args('trail').includes('--points') && args('both').includes('--points'));
a.ok(!args('keys').includes('--points') && !args('none').includes('--points'));
a.deepEqual(args('keys').slice(-3), ['--passthrough-json', '["^a$"]', '--diagonals']);
a.equal(s.diagonals, true, 'diagonals on by default');
a.ok(!S.engineArgs(S.withValue(s, 'diagonals', false), '/g').includes('--diagonals'));
a.equal(S.withValue(s, 'diagonals', 'x').diagonals, true);
a.equal(S.step('moveThreshold', 12, 1), 14);
a.equal(S.step('moveThreshold', 60, 1), 60, 'stays at the top');
a.equal(S.step('moveThreshold', 4, -1), 4, 'stays at the bottom');
a.equal(S.step('hudFailMs', 'x', 1), 800, 'a bad value starts from the default');
a.equal(S.step('maxSegments', 6, -1), 5);
for (const k of S.EDITABLE) a.ok(['hudStyle', 'diagonals', 'passthroughApps'].includes(k) || S.RANGES[k], k + ' has a range');
a.deepEqual(S.toggledApps(['^a$'], '^steam$'), ['^a$', '^steam$'], 'add');
a.deepEqual(S.toggledApps(['^a$', '^steam$'], '^a$'), ['^steam$'], 'remove');
a.deepEqual(S.toggledApps(undefined, '^a$'), ['^a$']);
a.deepEqual(S.toggledApps(['^Steam$', '^a$'], '^steam$'), ['^a$'], 'case does not matter (D1)');
a.deepEqual(S.withValue(s, 'passthroughApps', S.toggledApps(s.passthroughApps, '^b\\.c$')).passthroughApps, ['^a$', '^b\\.c$']);
a.ok(S.showsKeys('both') && !S.showsKeys('trail') && S.showsTrail('both') && !S.showsTrail('none'));
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class SettingsJs(unittest.TestCase):
    def test_settings_js(self):
        r = subprocess.run(["node", "-e", SCRIPT, os.path.join(ROOT, "Settings.js")],
                           capture_output=True, text=True, timeout=20)
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
