"""Rules.js (QML, ES5 puro) probado con node: leer, agrupar, activar/desactivar y borrar reglas
sin perder lo que la ventana no conoce."""
import os
import shutil
import subprocess
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SCRIPT = r"""
const fs = require('fs'), a = require('assert');
const R = new Function(fs.readFileSync(process.argv[1], 'utf8').replace('.pragma library', '') +
  ';return {parse, serialize, arrows, appLabel, groups, flat, withEnabled, withoutRule, fingerprint,' +
  'BUILTINS, appPattern, appKey, cleanDescription, DESCRIPTION_MAX, isSequence, chord, draftOf, conflict, check, ruleFromDraft, withRule}')();

const text = JSON.stringify({
  version: 1, extra: {keep: true},
  rules: [
    {sequence: 'D', app: null, action: {builtin: 'window.minimize'}},
    {sequence: 'DR', app: '^google-chrome$', label: 'Close tab', action: {shortcut: 'CTRL + W'}, note: 'mine'},
    {sequence: 'D', app: '^com\\.mitchellh\\.ghostty$', action: {argv: ['notify-send', 'x', '{class}']}},
    {sequence: 'L', app: null, action: {builtin: 'workspace.previous'}, enabled: false},
    {sequence: 'RD', app: '^google-chrome$', action: {shortcut: 'F5'}}
  ]
});
const p = R.parse(text);
a.equal(p.error, '');
a.equal(R.parse('{bad').error, 'broken');
a.equal(R.parse('{"rules": 3}').error, 'shape');
a.equal(R.parse('[]').error, 'shape');
a.deepEqual(R.parse('').doc.rules, []);

a.equal(R.arrows('DRU'), '↓ → ↑');
a.equal(R.arrows('U9'), '↑ ↗');
a.equal(R.appLabel('^google-chrome$'), 'google-chrome');
a.equal(R.appLabel('^com\\.mitchellh\\.ghostty$'), 'com.mitchellh.ghostty');
a.equal(R.appLabel('^(foo|bar)$'), '^(foo|bar)$', 'a real regex is shown as it is');
a.equal(R.appLabel(null), '');

const g = R.groups(p.doc);
a.deepEqual(g.map(x => x.appLabel), ['', 'google-chrome', 'com.mitchellh.ghostty']);
a.deepEqual(g[0].items.map(v => v.index), [0, 3], 'globals first, file order kept');
a.deepEqual(g[1].items.map(v => v.index), [1, 4]);
a.equal(g[2].items[0].actionKind, 'argv');
a.equal(g[2].items[0].actionValue, 'notify-send x {class}');
a.equal(g[0].items[1].enabled, false);
a.deepEqual(R.flat(p.doc).map(v => v.index), [0, 3, 1, 4, 2]);

// apagar y encender: solo cambia esa regla; al encender se quita la clave
const k1 = R.fingerprint(p.doc.rules[1]);
const off = R.withEnabled(p.doc, 1, k1, false);
a.equal(off.rules[1].enabled, false);
a.equal(off.rules[1].note, 'mine', 'unknown rule fields survive');
a.deepEqual(off.extra, {keep: true}, 'unknown top-level fields survive');
a.deepEqual(off.rules[2], p.doc.rules[2], 'argv rule untouched');
a.equal(p.doc.rules[1].enabled, undefined, 'the input is not mutated');
const on = R.withEnabled(off, 1, R.fingerprint(off.rules[1]), true);
a.equal(R.serialize(on), R.serialize(p.doc), 'back on = the file as it was');

// la regla cambió por debajo: no se toca nada
a.equal(R.withEnabled(p.doc, 1, R.fingerprint(p.doc.rules[0]), false), null);
a.equal(R.withoutRule(p.doc, 9, k1), null);

const del = R.withoutRule(p.doc, 1, k1);
a.equal(del.rules.length, 4);
a.equal(del.rules[1].action.argv[0], 'notify-send');
a.deepEqual(del.extra, {keep: true});
a.ok(R.serialize(del).endsWith('}\n'));

// editor (C4)
a.equal(R.appPattern('com.mitchellh.ghostty'), '^com\\.mitchellh\\.ghostty$');
a.equal(R.appLabel(R.appPattern('com.mitchellh.ghostty')), 'com.mitchellh.ghostty');
a.ok(R.isSequence('U9') && !R.isSequence('UU') && !R.isSequence('X') && !R.isSequence(''));
a.equal(R.chord(['SHIFT', 'CTRL'], 'TAB'), 'CTRL + SHIFT + TAB');
a.equal(R.chord([], 'F5'), 'F5');
a.equal(R.chord(['CTRL'], 'a;b'), '', 'unsafe key names are refused');
a.deepEqual(R.draftOf(p.doc.rules[1]), {sequence: 'DR', app: '^google-chrome$', kind: 'shortcut', value: 'CTRL + W', description: 'Close tab'});
const d0 = {sequence: 'DR', app: '^google-chrome$', kind: 'shortcut', value: 'CTRL + T'};
a.equal(R.check(p.doc, d0, -1), 'duplicate');
a.equal(R.check(p.doc, d0, 1), '', 'editing itself is not a duplicate');
a.equal(R.check(p.doc, Object.assign({}, d0, {app: null}), -1), '', 'same sequence, other app');
a.equal(R.check(p.doc, Object.assign({}, d0, {sequence: ''}), -1), 'noSequence');
a.equal(R.check(p.doc, {sequence: 'U', app: null, kind: 'builtin', value: 'nope'}, -1), 'noAction');
a.equal(R.check(p.doc, {sequence: 'L', app: null, kind: 'builtin', value: 'window.minimize'}, -1), 'duplicate', 'a disabled rule still counts');
// editar: conserva campos; la etiqueta es la descripción del borrador (D4): vacía = sin label
const same = R.ruleFromDraft(p.doc.rules[1], Object.assign({}, R.draftOf(p.doc.rules[1]), {sequence: '9'}));
a.equal(same.label, 'Close tab'); a.equal(same.note, 'mine'); a.equal(same.sequence, '9');
const changed = R.ruleFromDraft(p.doc.rules[1], d0);
a.equal(changed.label, undefined); a.deepEqual(changed.action, {shortcut: 'CTRL + T'}); a.equal(changed.note, 'mine');
const fresh = R.ruleFromDraft(null, {sequence: 'U', app: null, kind: 'builtin', value: 'workspace.next'});
a.deepEqual(fresh, {sequence: 'U', app: null, action: {builtin: 'workspace.next'}});
a.equal(R.withRule(p.doc, -1, '', fresh).rules.length, 6);
a.equal(R.withRule(p.doc, 1, k1, changed).rules[1].action.shortcut, 'CTRL + T');
a.equal(R.withRule(p.doc, 1, 'stale', changed), null);
// D4: descripción → label, limpia (una línea, sin control, ≤ 60), y nunca se interpreta.
const described = R.ruleFromDraft(null, {sequence: 'U', app: null, kind: 'builtin', value: 'workspace.next', description: '  <b>Next</b>\n\tdesk  '});
a.equal(described.label, '<b>Next</b> desk', 'markup is kept as text, spaces and control chars folded');
a.equal(R.cleanDescription('x'.repeat(80)).length, R.DESCRIPTION_MAX);
a.equal(R.cleanDescription(null), '');
const cleared = R.ruleFromDraft(p.doc.rules[1], Object.assign({}, R.draftOf(p.doc.rules[1]), {description: '   '}));
a.equal(cleared.label, undefined, 'an empty description removes the label');
console.log(JSON.stringify(R.BUILTINS));

// D1: la app no distingue mayúsculas: mismo grupo y duplicado.
const docCase = {rules: [{sequence: 'U', app: '^google-chrome$', action: {shortcut: 'CTRL + T'}},
                         {sequence: 'D', app: '^Google-chrome$', action: {shortcut: 'F5'}}]};
a.equal(R.groups(docCase).length, 1, 'one group for both spellings');
a.equal(R.conflict(docCase, 'U', '^Google-chrome$', -1), 0);
a.equal(R.check(docCase, {sequence: 'D', app: '^GOOGLE-CHROME$', kind: 'builtin', value: 'workspace.next'}, -1), 'duplicate');
a.equal(R.appKey(null), null);
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class RulesJs(unittest.TestCase):
    def test_rules_js(self):
        r = subprocess.run(["node", "-e", SCRIPT, os.path.join(ROOT, "Rules.js")],
                           capture_output=True, text=True, timeout=20)
        self.assertEqual(r.returncode, 0, r.stderr)
        # El catálogo del editor es el del motor.
        import json, sys
        sys.path.insert(0, os.path.join(ROOT, "engine"))
        import rules
        self.assertEqual(sorted(json.loads(r.stdout.strip().splitlines()[-1])), sorted(rules.BUILTINS))


if __name__ == "__main__":
    unittest.main()
