"""Shortcut.js (QML, ES5 puro) probado con node: el atajo de emergencia elegido en la ventana (C5)
y que nunca se pise un atajo ajeno."""
import os
import shutil
import subprocess
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SCRIPT = r"""
const fs = require('fs'), a = require('assert');
const K = new Function(fs.readFileSync(process.argv[1], 'utf8').replace('.pragma library', '') +
  ';return {normChord, emergencyProblem, bindOwners, shortcutLua, DESC}')();

a.equal(K.normChord('ctrl super + alt+g'), 'SUPER + CTRL + ALT + G');
a.equal(K.emergencyProblem('SUPER + CTRL + ALT + G'), '');
a.equal(K.emergencyProblem('CTRL + space'), '');
a.equal(K.emergencyProblem('G'), 'invalid', 'a bare key is not a shortcut');
a.equal(K.emergencyProblem('SHIFT + G'), 'noModifier', 'shift alone would eat a capital letter');
a.equal(K.emergencyProblem('SUPER + CTRL'), 'invalid', 'only modifiers');
a.equal(K.emergencyProblem('CTRL + "x'), 'invalid');
a.equal(K.emergencyProblem(5), 'invalid');

// hyprctl binds -j: SUPER(64)+CTRL(4)+ALT(8) G es nuestro; SUPER+ALT+H es de otro.
const binds = JSON.stringify([
  {modmask: 76, key: 'G', description: K.DESC},
  {modmask: 72, key: 'H', description: 'Something else'}]);
const owners = K.bindOwners(binds);
a.deepEqual(owners['SUPER + CTRL + ALT + G'], {own: 1, foreign: 0});
a.deepEqual(owners['SUPER + ALT + H'], {own: 0, foreign: 1});
a.equal(K.bindOwners('not json'), null);

// Uno libre: se suelta el anterior (nuestro) y se pone el nuevo.
let r = K.shortcutLua('SUPER + CTRL + ALT + J', ['SUPER + CTRL + ALT + G'], owners);
a.deepEqual(r.applied, ['SUPER + CTRL + ALT + J']);
a.ok(r.lua.includes('hl.unbind([[SUPER + CTRL + ALT + G]])') && r.lua.includes('hl.bind([[SUPER + CTRL + ALT + J]]'));
// Uno ajeno: no se toca (por eso la ventana lo mira antes de guardar).
r = K.shortcutLua('SUPER + ALT + H', [], owners);
a.equal(r.conflict, 'SUPER + ALT + H'); a.deepEqual(r.applied, []); a.ok(!r.lua.includes('hl.bind('));
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class ShortcutJs(unittest.TestCase):
    def test_shortcut_js(self):
        r = subprocess.run(["node", "-e", SCRIPT, os.path.join(ROOT, "Shortcut.js")],
                           capture_output=True, text=True, timeout=20)
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
