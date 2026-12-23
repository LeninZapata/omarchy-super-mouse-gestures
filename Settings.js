.pragma library

// Ajustes de settings.json: claves, valores por defecto y rangos (DATOS.md, «settings.json»).
// ES el único sitio donde viven: el motor no tiene defectos propios y recibe todo por
// argumentos (engineArgs). Pura (ES5): un valor desconocido o fuera de rango vuelve a su
// defecto; nunca lanza.

// none = nada en pantalla · keys = teclas · trail = raya · both = teclas y raya (Lenin, 2026-12-20)
var HUD_STYLES = ["none", "keys", "trail", "both"]

function showsKeys(style) { return style === "keys" || style === "both" }
function showsTrail(style) { return style === "trail" || style === "both" }
var RANGES = {
  moveThreshold: [4, 60],
  segmentMin: [10, 200],
  maxSegments: [1, 10],
  hudFailMs: [200, 3000],
  hudScale: [50, 200]
}

// Lo que la ventana de ajustes (y el menú del icono) puede cambiar con setSetting. `enabled`,
// `devices` (--probe) y el atajo (se mira antes si está libre) tienen su propio camino en Service.qml.
var EDITABLE = ["hudStyle", "hudScale", "hudFailMs", "moveThreshold", "segmentMin", "maxSegments", "diagonals",
                "passthroughApps"]

// Cuánto mueve cada −/+ de la ventana (sin campos de texto: decisión de la C, 2026-12-20).
var STEPS = { moveThreshold: 2, segmentMin: 5, maxSegments: 1, hudFailMs: 100, hudScale: 10 }

function defaults() {
  return {
    enabled: false,
    devices: [],
    moveThreshold: 12,
    segmentMin: 40,
    maxSegments: 6,
    hudStyle: "keys",
    hudFailMs: 700,
    hudScale: 120,
    passthroughApps: [],
    diagonals: true,
    emergencyShortcut: "SUPER + CTRL + ALT + G"
  }
}

function inRange(key, v) {
  var r = RANGES[key]
  return typeof v === "number" && Math.floor(v) === v && v >= r[0] && v <= r[1]
}

// Un atajo es MODS + TECLA: solo letras, números y _ (va dentro de Lua en hyprctl eval).
function isChord(s) {
  return typeof s === "string" && /^\s*[A-Za-z0-9_]+(\s*\+\s*[A-Za-z0-9_]+)*\s*$/.test(s)
}

function normalizeDevices(list) {
  var out = []
  if (!(list instanceof Array)) return out
  for (var i = 0; i < list.length; i++) {
    var d = list[i]
    if (!d || typeof d.name !== "string" || d.name.length === 0 || d.name.length > 200) continue
    out.push({ name: d.name, phys: typeof d.phys === "string" ? d.phys.slice(0, 200) : "" })
  }
  return out
}

// Regex de class (las valida el motor con Python `re`: aquí solo forma y tope).
function normalizeApps(list) {
  var out = []
  if (!(list instanceof Array)) return out
  for (var i = 0; i < list.length && out.length < 50; i++)
    if (typeof list[i] === "string" && list[i].length > 0 && list[i].length <= 200) out.push(list[i])
  return out
}

function normalize(raw) {
  var d = defaults()
  if (!raw || typeof raw !== "object") return d
  var s = {
    enabled: raw.enabled === true,
    devices: normalizeDevices(raw.devices),
    passthroughApps: normalizeApps(raw.passthroughApps),
    hudStyle: HUD_STYLES.indexOf(raw.hudStyle) >= 0 ? raw.hudStyle : d.hudStyle,
    diagonals: raw.diagonals !== false,
    emergencyShortcut: isChord(raw.emergencyShortcut) ? raw.emergencyShortcut.trim() : d.emergencyShortcut
  }
  for (var key in RANGES) s[key] = inRange(key, raw[key]) ? raw[key] : d[key]
  return s
}

// Cambiar un ajuste desde el menú del icono (B5): pasa por normalize, así un valor malo vuelve a
// su defecto en vez de guardarse.
function withValue(s, key, value) {
  var copy = JSON.parse(JSON.stringify(s))
  copy[key] = value
  return normalize(copy)
}

// Siguiente valor de un −/+: se queda dentro del rango; uno fuera de rango o raro empieza en el
// defecto.
function step(key, current, dir) {
  var r = RANGES[key]
  if (!r) return current
  var cur = inRange(key, current) ? current : defaults()[key]
  return Math.max(r[0], Math.min(r[1], cur + (dir < 0 ? -1 : 1) * STEPS[key]))
}

// Poner o quitar una app de passthroughApps (C5). `pattern` es la regex tal cual está en la lista
// (o la que sale de la class de una ventana abierta): se compara como texto, sin mayúsculas (D1:
// el motor tampoco las distingue), nunca se interpreta.
function toggledApps(list, pattern) {
  var key = String(pattern).toLowerCase()
  var out = (list || []).filter(function(p) { return String(p).toLowerCase() !== key })
  if (out.length === (list || []).length) out.push(pattern)
  return out
}

function withEnabled(s, on) {
  var copy = JSON.parse(JSON.stringify(s))
  copy.enabled = on === true
  return copy
}

// Argumentos del motor (engine/main.py --run). Si cambian con el motor encendido, se relanza.
function engineArgs(s, gesturesPath) {
  return ["--run",
          "--devices-json", JSON.stringify(s.devices),
          "--move-threshold", String(s.moveThreshold),
          "--segment-min", String(s.segmentMin),
          "--max-segments", String(s.maxSegments),
          "--gestures", gesturesPath,
          "--passthrough-json", JSON.stringify(s.passthroughApps)]
    .concat(showsTrail(s.hudStyle) ? ["--points"] : [])
    .concat(s.diagonals ? ["--diagonals"] : [])
}
