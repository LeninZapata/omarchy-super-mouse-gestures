.pragma library

// Atajo de emergencia (ESQUEMA M4.T3.S1): se registra en caliente con `hyprctl eval`, nunca en
// bindings.lua, y se repone tras cada recarga de Hyprland. Su orden mata al motor con pkill, sin
// pasar por el shell: funciona aunque el shell esté colgado. El servicio ve la salida no pedida
// y pone enabled=false (Service.qml, onEngineExit). Lógica tomada de super-workspace-lock/Gate.js.
// Pura (ES5).

var MOD_ORDER = ["SUPER", "CTRL", "ALT", "SHIFT"]
var MOD_ALIAS = { CONTROL: "CTRL", META: "SUPER", WIN: "SUPER", MOD4: "SUPER" }
var MODMASK = [[64, "SUPER"], [4, "CTRL"], [8, "ALT"], [1, "SHIFT"]]
// La descripción identifica el atajo como nuestro en `hyprctl binds -j` (no es texto de UI).
var DESC = "Super Mouse Gestures: emergency off"
var KILL_CMD = "pkill -TERM -f 'super-mouse-gestures/engine/main.py --run'"

// "super ctrl + alt + g" → "SUPER + CTRL + ALT + G"; null si no es válido.
function normChord(s) {
  if (typeof s !== "string") return null
  var tokens = s.toUpperCase().split(/[\s+]+/).filter(function(t) { return t.length > 0 })
  if (tokens.length === 0) return null
  for (var i = 0; i < tokens.length; i++) {
    if (!/^[A-Z0-9_]+$/.test(tokens[i])) return null
    if (MOD_ALIAS[tokens[i]]) tokens[i] = MOD_ALIAS[tokens[i]]
  }
  var key = tokens[tokens.length - 1]
  var mods = []
  for (var j = 0; j < tokens.length - 1; j++) {
    if (MOD_ORDER.indexOf(tokens[j]) === -1) return null
    if (mods.indexOf(tokens[j]) === -1) mods.push(tokens[j])
  }
  mods.sort(function(a, b) { return MOD_ORDER.indexOf(a) - MOD_ORDER.indexOf(b) })
  return mods.concat([key]).join(" + ")
}

// Atajo de emergencia elegido en la ventana (C5): "" si vale; si no, por qué. Sin Super, Ctrl ni
// Alt no vale: «G» o «SHIFT + G» a secas se comerían esa letra al escribir en cualquier sitio.
function emergencyProblem(chord) {
  var c = normChord(chord)
  if (!c) return "invalid"
  var parts = c.split(" + ")
  if (parts.length < 2 || MOD_ORDER.indexOf(parts[parts.length - 1]) >= 0) return "invalid"
  for (var i = 0; i < parts.length - 1; i++) if (parts[i] !== "SHIFT") return ""
  return "noModifier"
}

function luaStr(s) {
  var eq = ""
  while (String(s).indexOf("]" + eq + "]") !== -1) eq += "="
  return "[" + eq + "[" + s + "]" + eq + "]"
}

// `hyprctl binds -j` → { "SUPER + CTRL + ALT + G": { own: n, foreign: n } }; null si no se leyó.
function bindOwners(text) {
  var list
  try { list = JSON.parse(text) } catch (e) { return null }
  if (!(list instanceof Array)) return null
  var map = {}
  for (var i = 0; i < list.length; i++) {
    var b = list[i]
    if (!b || b.mouse) continue
    var mods = []
    for (var j = 0; j < MODMASK.length; j++)
      if ((Number(b.modmask) || 0) & MODMASK[j][0]) mods.push(MODMASK[j][1])
    var c = normChord(mods.concat([String(b.key || "")]).join(" + "))
    if (!c) continue
    var e = map[c] || (map[c] = { own: 0, foreign: 0 })
    if (b.description === DESC) e.own++
    else e.foreign++
  }
  return map
}

// Lua para dejar puesto `chord` y soltar el anterior. Solo se toca lo NUESTRO: si la tecla ya la
// usa otra cosa, no se pisa y vuelve en `conflict` (hl.unbind quitaría todo lo de esa tecla).
function shortcutLua(chord, previous, owners) {
  var c = normChord(chord)
  if (!owners) return { lua: "", applied: previous || [], conflict: "", retry: true }
  var lines = []
  var prev = previous || []
  for (var i = 0; i < prev.length; i++) {
    var p = normChord(prev[i])
    if (!p || p === c) continue
    var po = owners[p]
    if (po && po.own > 0 && po.foreign === 0) lines.push("pcall(function() hl.unbind(" + luaStr(p) + ") end)")
  }
  var applied = [], conflict = ""
  if (c) {
    var o = owners[c] || { own: 0, foreign: 0 }
    if (o.foreign > 0) conflict = c
    else {
      if (o.own > 0) lines.push("pcall(function() hl.unbind(" + luaStr(c) + ") end)")
      lines.push("hl.bind(" + luaStr(c) + ", hl.dsp.exec_cmd(" + luaStr(KILL_CMD) + "), { description = " + luaStr(DESC) + " })")
      applied.push(c)
    }
  }
  return { lua: lines.join("; "), applied: applied, conflict: conflict, retry: false }
}

// ESC durante un gesto (ESQUEMA M1.T2.S5): un atajo TEMPORAL que solo existe mientras dura el gesto
// y manda SIGUSR1 al motor (que lo abandona sin clic ni acción). Se guarda en _G y se quita con
// :remove(): nunca hl.unbind, que borraría también lo que otros hayan atado a ESC.
var ESC_DESC = "Super Mouse Gestures: cancel gesture"

function escAddLua(pid) {
  var g = "_G.smg_esc"
  return "if " + g + " then pcall(function() " + g + ":remove() end) end "
    + g + " = hl.bind(\"Escape\", hl.dsp.exec_cmd(\"kill -USR1 " + Math.floor(Number(pid)) + "\"), "
    + "{ description = " + luaStr(ESC_DESC) + " })"
}

function escRemoveLua() {
  return "if _G.smg_esc then pcall(function() _G.smg_esc:remove() end) _G.smg_esc = nil end"
}

function releaseLua(applied) {
  var lines = []
  for (var i = 0; i < (applied || []).length; i++)
    lines.push("pcall(function() hl.unbind(" + luaStr(applied[i]) + ") end)")
  return lines.join("; ")
}

// La ventana de ajustes nace donde Hyprland quiera: se busca por el prefijo de su título, se le
// da tamaño (sin pasarse del monitor), se centra y se enfoca. Mismo truco que super-workspace-lock.
var SETTINGS_TITLE_PREFIX = "Super Mouse Gestures \u2014 "
function focusSettingsLua(width, height) {
  return 'local win = nil; '
    + 'for _, w in ipairs(hl.get_windows()) do '
    + 'if w.title and string.find(w.title, ' + luaStr(SETTINGS_TITLE_PREFIX) + ', 1, true) == 1 then win = w end end; '
    + 'if not win then return end; '
    + 'local sel = "address:" .. win.address; '
    + 'local m = hl.get_active_monitor(); '
    + 'if m and m.width then '
    + 'local mw = math.floor(m.width / m.scale); local mh = math.floor(m.height / m.scale); '
    + 'hl.dispatch(hl.dsp.window.resize({ x = math.min(' + Math.floor(width) + ', math.floor(mw * 0.92)), y = math.min('
    + Math.floor(height) + ', math.floor(mh * 0.9)), relative = false, window = sel })); '
    + 'hl.dispatch(hl.dsp.window.center({ window = sel })) end; '
    + 'hl.dispatch(hl.dsp.focus({ window = sel }))'
}
