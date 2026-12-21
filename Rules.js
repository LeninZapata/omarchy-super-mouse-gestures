.pragma library

// Reglas de gestures.json para la ventana de ajustes (M7.T1.S4, DATOS.md «gestures.json»).
// Puro (ES5), sin QML: lo prueba tests/test_rules_js.py con node. El documento se guarda ENTERO y
// tal cual se leyó: solo se toca la regla que se cambia, así sobreviven los campos que la ventana
// no conoce y las reglas `argv` (que la ventana muestra pero no edita).

var ARROWS = { U: "↑", D: "↓", L: "←", R: "→", "9": "↗", "7": "↖", "3": "↘", "1": "↙" }

// Texto → { doc, error }. error: "" bien · "broken" JSON inválido · "shape" sin lista `rules`.
// Con error, doc es null y la ventana NO escribe (no se pisa un archivo que Lenin está editando).
function parse(text) {
  var doc = null
  try { doc = JSON.parse(text && String(text).trim().length > 0 ? text : "{}") } catch (e) { return { doc: null, error: "broken" } }
  if (!doc || typeof doc !== "object" || doc instanceof Array) return { doc: null, error: "shape" }
  if (doc.rules === undefined) doc.rules = []
  if (!(doc.rules instanceof Array)) return { doc: null, error: "shape" }
  return { doc: doc, error: "" }
}

function serialize(doc) { return JSON.stringify(doc, null, 2) + "\n" }

function arrows(seq) {
  if (typeof seq !== "string") return "?"
  var out = []
  for (var i = 0; i < seq.length; i++) out.push(ARROWS[seq.charAt(i)] || "?")
  return out.join(" ")
}

// "^google-chrome$" → "google-chrome", "^com\.mitchellh\.ghostty$" → "com.mitchellh.ghostty".
// Una regex con algo más que puntos escapados se enseña tal cual.
function appLabel(app) {
  if (typeof app !== "string" || app.length === 0) return ""
  var m = /^\^?((?:[A-Za-z0-9_\- ]|\\\.)+)\$?$/.exec(app)
  return m ? m[1].replace(/\\\./g, ".") : app
}

// Qué hace la acción: { kind, value }. kind: builtin | shortcut | argv | unknown.
function actionOf(rule) {
  var a = rule && rule.action
  if (!a || typeof a !== "object") return { kind: "unknown", value: "" }
  if (typeof a.builtin === "string") return { kind: "builtin", value: a.builtin }
  if (typeof a.shortcut === "string") return { kind: "shortcut", value: a.shortcut }
  if (a.argv instanceof Array) return { kind: "argv", value: a.argv.map(String).join(" ").slice(0, 120) }
  return { kind: "unknown", value: "" }
}

// Huella de una regla: la ventana la manda con cada cambio y aquí se compara con la regla que hay
// ahora en ese índice. Si el archivo cambió por debajo (Lenin lo editó), no se toca nada.
function fingerprint(rule) { return JSON.stringify(rule) }

function view(rule, index) {
  var r = rule && typeof rule === "object" ? rule : {}
  var act = actionOf(r)
  return {
    index: index,
    key: fingerprint(rule),
    sequence: typeof r.sequence === "string" ? r.sequence : "",
    arrows: arrows(r.sequence),
    app: typeof r.app === "string" ? r.app : null,
    appLabel: appLabel(r.app),
    label: typeof r.label === "string" ? r.label.slice(0, 120) : "",
    actionKind: act.kind,
    actionValue: act.value,
    enabled: r.enabled !== false
  }
}

// Las reglas en grupos para la lista: primero las globales, luego cada app en el orden en que
// aparece en el archivo (dentro de una app gana la primera, así que el orden se respeta).
// Clave de una app para comparar (D1): el motor la casa sin distinguir mayúsculas, así que aquí
// `^Google-chrome$` y `^google-chrome$` son la misma app.
function appKey(app) { return typeof app === "string" ? app.toLowerCase() : null }

function groups(doc) {
  var out = [], byApp = {}
  var global = { app: null, appLabel: "", items: [] }
  out.push(global)
  var rules = doc && doc.rules instanceof Array ? doc.rules : []
  for (var i = 0; i < rules.length; i++) {
    var v = view(rules[i], i)
    if (v.app === null) { global.items.push(v); continue }
    var k = appKey(v.app)
    if (!byApp[k]) { byApp[k] = { app: v.app, appLabel: v.appLabel, items: [] }; out.push(byApp[k]) }
    byApp[k].items.push(v)
  }
  return global.items.length > 0 ? out : out.slice(1)
}

// Las reglas en el orden de la lista (para el cursor de teclado).
function flat(doc) {
  var g = groups(doc), out = []
  for (var i = 0; i < g.length; i++) out = out.concat(g[i].items)
  return out
}

function copy(doc) { return JSON.parse(JSON.stringify(doc)) }

function matches(doc, index, key) {
  return !!doc && doc.rules instanceof Array && index >= 0 && index < doc.rules.length
    && fingerprint(doc.rules[index]) === key
}

// Activar/desactivar: `enabled: false` apaga; al volver a encender se quita la clave (el motor
// la toma como encendida y el archivo queda como estaba). null si la regla ya no es la esperada.
function withEnabled(doc, index, key, on) {
  if (!matches(doc, index, key) || typeof doc.rules[index] !== "object" || doc.rules[index] === null) return null
  var next = copy(doc)
  if (on) delete next.rules[index].enabled
  else next.rules[index].enabled = false
  return next
}

function withoutRule(doc, index, key) {
  if (!matches(doc, index, key)) return null
  var next = copy(doc)
  next.rules.splice(index, 1)
  return next
}

// ------------------------------------------------------------- editor (C4)
// Catálogo de acciones `builtin`: LA MISMA lista que BUILTINS de engine/rules.py (lo comprueba
// tests/test_rules_js.py, para que no diverjan). El nombre visible está en i18n: action.<id>.
var BUILTINS = ["window.minimize", "workspace.previous", "workspace.next"]
var MOD_ORDER = ["SUPER", "CTRL", "ALT", "SHIFT"]

// Clase de una ventana → regex exacta, como las que escribe Lenin a mano: ^google-chrome$.
function appPattern(cls) {
  return "^" + String(cls).replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "$"
}

function isSequence(seq) {
  return typeof seq === "string" && /^[UDLR9713]{1,10}$/.test(seq) && !/(.)\1/.test(seq)
}

// Atajo capturado → "CTRL + SHIFT + TAB" (modificadores en el orden del motor). "" si la tecla no
// es un nombre seguro (va dentro de Lua: solo letras, cifras y _, como KEY_RE del motor).
function chord(mods, key) {
  if (typeof key !== "string" || !/^[A-Za-z0-9_]{1,24}$/.test(key)) return ""
  var m = MOD_ORDER.filter(function(x) { return mods.indexOf(x) >= 0 })
  return m.concat([key]).join(" + ")
}

// Borrador del editor: { sequence, app (regex o null), kind ("builtin" | "shortcut"), value }.
function draftOf(rule) {
  if (!rule) return { sequence: "", app: null, kind: "builtin", value: "", description: "" }
  var act = actionOf(rule)
  return {
    sequence: typeof rule.sequence === "string" ? rule.sequence : "",
    app: typeof rule.app === "string" ? rule.app : null,
    kind: act.kind === "shortcut" ? "shortcut" : "builtin",
    value: act.kind === "shortcut" || act.kind === "builtin" ? act.value : "",
    description: typeof rule.label === "string" ? cleanDescription(rule.label) : ""
  }
}

// Descripción de una regla (D4): el único texto libre de la ventana. Una línea, sin caracteres de
// control, espacios juntados, como mucho DESCRIPTION_MAX. Se pinta siempre como texto plano.
var DESCRIPTION_MAX = 60
function cleanDescription(text) {
  return String(text === undefined || text === null ? "" : text)
    .replace(/[\u0000-\u001f\u007f]/g, " ").replace(/\s+/g, " ").trim().slice(0, DESCRIPTION_MAX).trim()
}

// Índice de otra regla con la misma secuencia y la misma app (apagada también cuenta); -1 si no.
function conflict(doc, sequence, app, exceptIndex) {
  var rules = doc && doc.rules instanceof Array ? doc.rules : []
  for (var i = 0; i < rules.length; i++) {
    if (i === exceptIndex || !rules[i] || typeof rules[i] !== "object") continue
    var a = typeof rules[i].app === "string" ? rules[i].app : null
    if (rules[i].sequence === sequence && appKey(a) === appKey(app)) return i
  }
  return -1
}

// "" si se puede guardar; si no, por qué: noSequence · noAction · duplicate.
function check(doc, draft, exceptIndex) {
  if (!isSequence(draft.sequence)) return "noSequence"
  if (draft.kind === "builtin" ? BUILTINS.indexOf(draft.value) < 0 : chord([], String(draft.value).split(" + ").pop()) === "") return "noAction"
  if (conflict(doc, draft.sequence, draft.app, exceptIndex) >= 0) return "duplicate"
  return ""
}

// La regla que se guarda. Al editar se parte de la original (conserva lo que no se conoce); si la
// acción cambia, el `label` se quita: el nombre vuelve a salir de la acción (etiqueta automática).
function ruleFromDraft(original, draft) {
  var r = original ? copy(original) : {}
  r.sequence = draft.sequence
  r.app = draft.app
  var before = original ? actionOf(original) : { kind: "", value: "" }
  if (before.kind !== draft.kind || before.value !== draft.value)
    r.action = draft.kind === "builtin" ? { builtin: draft.value } : { shortcut: draft.value }
  // D4: la etiqueta es la descripción del editor; vacía = sin `label` (el nombre sale de la acción).
  var label = cleanDescription(draft.description)
  if (label) r.label = label
  else delete r.label
  return r
}

// Guardar: index -1 = nueva (al final); si no, reemplaza la regla si sigue siendo la que se editaba.
function withRule(doc, index, key, rule) {
  if (!doc || !(doc.rules instanceof Array)) return null
  var next = copy(doc)
  if (index < 0) { next.rules.push(rule); return next }
  if (!matches(doc, index, key)) return null
  next.rules[index] = rule
  return next
}
