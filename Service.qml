import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Hyprland
import qs.Commons as Commons
import "Settings.js" as Settings
import "Shortcut.js" as Shortcut
import "Rules.js" as Rules

// Servicio del plugin: vive mientras el shell corre (keepLoaded). Es el dueño del proceso del
// motor (engine/main.py) y de settings.json (DATOS.md). El motor es su proceso hijo: si el
// shell muere, el motor recibe SIGTERM (PR_SET_PDEATHSIG) y el kernel suelta el ratón.
Item {
  id: root

  // Los inyecta el shell si existen.
  property var shell: null
  property var manifest: null

  readonly property string pluginId: "leninzapata.super-mouse-gestures"
  readonly property string home: Quickshell.env("HOME")
  readonly property string configDir: home + "/.config/omarchy/super-mouse-gestures"
  readonly property string stateDir: home + "/.local/state/omarchy/super-mouse-gestures"
  readonly property string gesturesPath: configDir + "/gestures.json"
  readonly property string logPath: stateDir + "/engine.log"
  readonly property string enginePath: decodeURIComponent(Qt.resolvedUrl("engine/main.py").toString().replace(/^file:\/\//, ""))
  // La orden que da acceso a UN ratón y a /dev/uinput (regla udev uaccess): se enseña tal cual.
  readonly property string setupCommand: "sudo " + decodeURIComponent(Qt.resolvedUrl("bin/setup-access").toString().replace(/^file:\/\//, ""))

  property bool storageReady: false
  property string storageError: ""        // por qué no se cargan los ajustes (carpetas o archivos no privados)
  property bool settingsLoaded: false
  property bool settingsBroken: false
  property var settings: Settings.defaults()

  property bool engineReady: false
  property bool stopRequested: false      // la salida del motor la pidió este servicio
  property bool restartPending: false     // cambió un ajuste con el motor encendido
  property bool shuttingDown: false
  property string runningArgs: ""
  property string lastError: ""
  property string lastNotice: ""          // última clave de aviso (para el IPC y las pruebas)
  property var lastEvent: null
  property int eventCount: 0             // cuenta todos los eventos: deja seguirlos por IPC sin perder ninguno

  // Cada línea del motor, ya parseada. La escucha el HUD (corte A6).
  signal engineEvent(var ev)
  signal gestureRecorded(string seq)      // C1: lo que se dibujó tras startRecording()
  property bool recording: false

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  Component.onDestruction: {
    shuttingDown = true
    // El atajo se suelta con el plugin: sin servicio no hay motor que apagar.
    if (appliedShortcuts.length > 0) Quickshell.execDetached(["hyprctl", "eval", Shortcut.releaseLua(appliedShortcuts)])
    if (escApplied) Quickshell.execDetached(["hyprctl", "eval", Shortcut.escRemoveLua()])
  }

  // ----------------------------------------------------------------- ajustes
  // bin/prepare-storage: carpetas 700 y archivos 600, del usuario y sin enlaces. Si algo no cuadra NO
  // se cargan ajustes ni reglas (fail closed): el motor no arranca y se dice por qué.
  Process {
    id: initProc
    command: ["sh", decodeURIComponent(Qt.resolvedUrl("bin/prepare-storage").toString().replace(/^file:\/\//, "")),
              root.configDir, root.stateDir]
    running: true
    // La salida y el código pueden llegar en cualquier orden: se decide cuando están los dos.
    property int code: -1
    property bool outDone: false
    stdout: StdioCollector { id: initOut; onStreamFinished: { initProc.outDone = true; root.finishStorage() } }
    onExited: (exitCode, exitStatus) => { code = exitCode; root.finishStorage() }
  }

  function finishStorage() {
    if (initProc.code < 0 || !initProc.outDone || storageReady || storageError) return
    if (initProc.code === 0) { storageReady = true; return }
    storageError = initOut.text.trim().slice(0, 300) || ("check failed (" + initProc.code + ")")
    log("storage refused: " + storageError)
    notify("notify.storage", storageError)
  }

  FileView {
    id: settingsFile
    path: root.storageReady ? root.configDir + "/settings.json" : ""
    watchChanges: true
    atomicWrites: true
    printErrors: false
    onLoaded: root.applySettingsText(text())
    onLoadFailed: if (root.storageReady) root.applySettingsText("{}")
    onFileChanged: reload()
  }

  function applySettingsText(raw) {
    var parsed = null
    try { parsed = JSON.parse(raw && raw.trim().length > 0 ? raw : "{}") } catch (e) { parsed = null }
    // Archivo roto: valores por defecto (motor apagado) y no se pisa hasta el próximo cambio.
    settingsBroken = parsed === null
    settings = Settings.normalize(parsed)
    var first = !settingsLoaded
    settingsLoaded = true
    if (first || Shortcut.normChord(settings.emergencyShortcut) !== (appliedShortcuts[0] || null)) applyShortcut()
    reconcile()
  }

  function saveEnabled(on) { writeSettings(Settings.withEnabled(settings, on)) }

  // Todo cambio de settings.json pasa por aquí: se escribe entero y el motor se lleva a lo nuevo.
  function writeSettings(next) {
    settings = next
    settingsBroken = false
    settingsFile.setText(JSON.stringify(settings, null, 2) + "\n")
    reconcile()
  }

  // ----------------------------------------------------- reglas (gestures.json)
  // La ventana lee y escribe el archivo ENTERO (Rules.js conserva lo que no conoce). El motor lo
  // relee solo cuando cambia su fecha. Con el archivo roto no se escribe nada: se dice y se espera.
  property var gesturesDoc: null
  property string gesturesError: ""       // "" · "broken" · "shape" · "missing"
  property int gesturesRevision: 0        // sube con cada lectura: la ventana se refresca con él

  FileView {
    id: gesturesFile
    path: root.storageReady ? root.gesturesPath : ""
    watchChanges: true
    atomicWrites: true
    printErrors: false
    onLoaded: root.applyGesturesText(text())
    onLoadFailed: if (root.storageReady) { root.gesturesDoc = null; root.gesturesError = "missing"; root.gesturesRevision++ }
    onFileChanged: reload()
  }

  function applyGesturesText(raw) {
    var p = Rules.parse(raw)
    gesturesDoc = p.doc
    gesturesError = p.error
    gesturesRevision++
  }

  function saveGestures(doc) {
    if (!doc) return false
    gesturesDoc = doc
    gesturesRevision++
    gesturesFile.setText(Rules.serialize(doc))
    return true
  }

  // index + key (Rules.fingerprint): si la regla ya no es la que la ventana veía, no se toca.
  function setRuleEnabled(index, key, on) {
    return gesturesError === "" && saveGestures(Rules.withEnabled(gesturesDoc, index, key, on))
  }
  function deleteRule(index, key) {
    return gesturesError === "" && saveGestures(Rules.withoutRule(gesturesDoc, index, key))
  }

  // ------------------------------------------------------------------ motor
  // Lleva el proceso al estado que piden los ajustes. Se llama tras cada cambio.
  function reconcile() {
    if (!settingsLoaded || shuttingDown) return
    // En pausa (E1, Keyboard Lock con algo bloqueado): motor parado, `enabled` intacto.
    if (paused) {
      if (engineProc.running && !stopRequested) stopEngine()
      return
    }
    // Escuchando qué ratón se mueve (C5): el motor suelta el suyo, si no --probe no lo oiría.
    if (probing) {
      if (engineProc.running && !stopRequested) stopEngine()
      return
    }
    if (settings.enabled && settings.devices.length === 0) {
      notify("notify.noDevice", "")
      saveEnabled(false)
      return
    }
    var args = JSON.stringify(Settings.engineArgs(settings, gesturesPath))
    if (settings.enabled) {
      if (engineProc.running && args !== runningArgs) {
        restartPending = true
        stopEngine()
      } else if (!engineProc.running) {
        startEngine(args)
      }
    } else if (engineProc.running) {
      stopEngine()
    }
  }

  function startEngine(args) {
    runningArgs = args
    engineReady = false
    stopRequested = false
    lastError = ""
    log("start " + args)
    // sh solo para mandar stderr a engine.log (vaciado en cada arranque); `exec` deja al motor
    // como hijo directo del shell, que es lo que necesita PR_SET_PDEATHSIG.
    engineProc.exec(["sh", "-c", 'umask 077; log=$1; shift; exec python3 -E -s "$@" 2>"$log"', "engine",
                     logPath, enginePath].concat(JSON.parse(args)))
  }

  function stopEngine() {
    stopRequested = true
    engineProc.signal(15)
  }

  Process {
    id: engineProc
    stdout: SplitParser {
      onRead: data => root.onEngineLine(data)
    }
    onExited: (exitCode, exitStatus) => root.onEngineExit(exitCode)
  }

  function onEngineLine(line) {
    var ev = null
    try { ev = JSON.parse(line) } catch (e) { return }
    if (!ev || typeof ev.ev !== "string") return
    lastEvent = ev
    eventCount++
    if (ev.ev === "ready") {
      engineReady = true
      // El motor crea gestures.json si faltaba: se vuelve a leer.
      if (gesturesError === "missing") gesturesFile.reload()
      if (ev.again) notify("notify.mouseBack", "")
    } else if (ev.ev === "lost") {
      notify("notify.mouseLost", "")
    }
    if (ev.ev === "error") lastError = String(ev.msg || "").slice(0, 300)
    if (ev.ev === "recorded") {
      var was = recording
      recording = false
      recordTimer.stop()
      if (was && !ev.cancelled) gestureRecorded(String(ev.seq || ""))
    }
    if (ev.ev === "start") escWanted = true
    else if (ev.ev === "end" || ev.ev === "click" || ev.ev === "cancel") escWanted = false
    syncEsc()
    engineEvent(ev)
  }

  // ------------------------------------------- ESC durante el gesto (M1.T2.S5)
  // Un solo proceso y en orden: un gesto muy corto no deja el atajo puesto por una carrera.
  property bool escWanted: false
  property bool escApplied: false

  function syncEsc() {
    if (escProc.running || escWanted === escApplied) return
    if (escWanted && !engineProc.running) { escWanted = false; return }
    var lua = escWanted ? Shortcut.escAddLua(engineProc.processId) : Shortcut.escRemoveLua()
    escApplied = escWanted
    escProc.exec(["hyprctl", "eval", lua])
  }

  Process {
    id: escProc
    onExited: root.syncEsc()
  }

  // Códigos de salida de engine/main.py: 0 señal (apagado limpio), 3 el ratón elegido no está al
  // arrancar, 4 sin acceso al ratón o a /dev/uinput (falta bin/setup-access); otro = fallo. Si se desconecta con el motor en marcha, el motor NO sale: avisa `lost`
  // y lo retoma al volver (`ready` con `again`).
  function onEngineExit(code) {
    engineReady = false
    escWanted = false
    syncEsc()
    log("exit " + code + (stopRequested ? " (requested)" : ""))
    if (shuttingDown) return
    if (probing) {
      restartPending = false
      stopRequested = false
      runProbe()
      return
    }
    if (restartPending) {
      restartPending = false
      stopRequested = false
      reconcile()
      return
    }
    if (stopRequested) {
      stopRequested = false
      return
    }
    // Salida que el servicio no pidió (atajo de emergencia, ratón ausente, fallo): se apaga del
    // todo para que no se relance solo al reiniciar el shell (PLAN.md §3, hueco de la puerta 4).
    if (settings.enabled) {
      if (code === 4) notify("notify.noAccess", setupCommand)
      else notify(code === 3 ? "notify.mouseMissing" : code === 0 ? "notify.stopped" : "notify.crashed", lastError)
      saveEnabled(false)
    }
  }

  // ------------------------------------------------------- atajo de emergencia
  property var appliedShortcuts: []
  property string shortcutConflict: ""

  // Una sola consulta a la vez: si llega otra mientras corre, se repite al terminar.
  property bool shortcutAgain: false
  function applyShortcut() {
    if (bindsProc.running) { shortcutAgain = true; return }
    bindsProc.exec(["hyprctl", "binds", "-j"])
  }

  Process {
    id: bindsProc
    onExited: if (root.shortcutAgain) { root.shortcutAgain = false; root.applyShortcut() }
    stdout: StdioCollector {
      onStreamFinished: {
        var s = Shortcut.shortcutLua(root.settings.emergencyShortcut, root.appliedShortcuts, Shortcut.bindOwners(text))
        root.appliedShortcuts = s.applied
        if (s.conflict && s.conflict !== root.shortcutConflict) root.notify("notify.shortcutConflict", s.conflict)
        root.shortcutConflict = s.conflict
        if (s.lua.length > 0) Quickshell.execDetached(["hyprctl", "eval", s.lua])
        if (s.retry) shortcutRetry.restart()
      }
    }
  }
  Timer { id: shortcutRetry; interval: 3000; onTriggered: if (root.settingsLoaded) root.applyShortcut() }

  Connections {
    target: Hyprland
    // Una recarga de Hyprland borra lo puesto en caliente: se vuelve a registrar.
    function onRawEvent(event) {
      if (event && event.name === "configreloaded") reloadTimer.restart()
    }
  }
  Timer {
    id: reloadTimer
    interval: 300
    onTriggered: if (root.settingsLoaded) { root.appliedShortcuts = []; root.applyShortcut() }
  }

  // ------------------------------------------------------------- las teclas
  // La capa del HUD vive aquí y escucha engineEvent (Hud.qml).
  Hud { service: root }
  Trail { service: root }

  // ------------------------------------------------------------------ avisos
  function notify(key, detail) {
    lastNotice = key
    var msg = strings.t(key)
    if (detail) msg += "\n" + detail
    Quickshell.execDetached(["notify-send", "-a", strings.t("plugin.name"), strings.t("plugin.name"), msg])
  }

  function log(msg) { Quickshell.execDetached(["logger", "-t", "super-mouse-gestures", msg]) }

  // Clic en el icono de la barra (BarWidget.qml).
  function toggleFromBar() {
    if (settingsLoaded) saveEnabled(!settings.enabled)
  }

  // Menú del icono (B5) y ventana de ajustes (C2): solo las claves de Settings.EDITABLE. Lo que
  // cambia los argumentos del motor (umbrales, hudStyle por --points) lo relanza reconcile().
  function setSetting(key, value) {
    if (!settingsLoaded || Settings.EDITABLE.indexOf(key) < 0) return
    writeSettings(Settings.withValue(settings, key, value))
  }

  // Grabar (M7.T1.S3): el motor devuelve el siguiente gesto sin ejecutarlo (SIGUSR2). Sin motor
  // encendido no se puede: devuelve false y la ventana lo dice.
  function startRecording() {
    if (!engineProc.running || !engineReady) return false
    recording = true
    recordTimer.restart()
    Quickshell.execDetached(["kill", "-USR2", String(engineProc.processId)])
    return true
  }

  // Cancelar «Grabar» (C4): SIGUSR1 sin gesto en curso desarma al motor, que contesta `recorded`
  // con `cancelled`. Así el siguiente gesto vuelve a ejecutarse en vez de perderse.
  function cancelRecording() {
    if (!recording) return
    recording = false
    recordTimer.stop()
    if (engineProc.running) Quickshell.execDetached(["kill", "-USR1", String(engineProc.processId)])
  }

  // El motor caduca la petición a los 30 s sin decir nada: la ventana deja de esperar a la vez.
  Timer { id: recordTimer; interval: 30500; onTriggered: root.recording = false }

  // Guardar desde el editor (C4). index -1 = nueva. "" si se guardó; si no, la razón (Rules.check,
  // o "stale" si la regla cambió en el archivo mientras se editaba, o "file" si el JSON está roto).
  function saveRule(index, key, draft) {
    if (gesturesError !== "" || !gesturesDoc) return "file"
    var why = Rules.check(gesturesDoc, draft, index)
    if (why) return why
    var original = index >= 0 ? gesturesDoc.rules[index] : null
    var next = Rules.withRule(gesturesDoc, index, key, Rules.ruleFromDraft(original, draft))
    return saveGestures(next) ? "" : "stale"
  }

  // ------------------------------------------------ pausa temporal (M4.T2.S5, E1)
  // Otro plugin (Super Keyboard Lock, mientras tiene algo bloqueado) pide que los gestos no
  // funcionen: el motor se para y suelta el ratón, pero `enabled` NO cambia ni se guarda nada. Cada
  // dueño pide y suelta la suya; vuelve cuando no queda ninguna. Reiniciar el shell la borra.
  property var pauseOwners: []
  readonly property bool paused: pauseOwners.length > 0

  function pauseOwner(owner) {
    var o = String(owner || "")
    return /^[a-z0-9._-]{1,40}$/.test(o) ? o : ""
  }
  function pause(owner) {
    var o = pauseOwner(owner)
    if (!o) return false
    if (pauseOwners.indexOf(o) < 0) { pauseOwners = pauseOwners.concat([o]); log("pause " + o) }
    reconcile()
    return true
  }
  function resume(owner) {
    var o = pauseOwner(owner)
    if (!o) return false
    if (pauseOwners.indexOf(o) >= 0) { pauseOwners = pauseOwners.filter(function(x) { return x !== o }); log("resume " + o) }
    reconcile()
    return true
  }

  // ------------------------------------------- elegir el ratón (M7.T1.S5, C5)
  // `--probe` escucha SIN tomar todos los ratones unos segundos y dice cuál se movió más. Ese pasa
  // a ser `devices` (uno solo; varios, a mano en settings.json). Mientras escucha el motor está
  // parado: con su grab puesto, el ratón elegido no le llegaría a --probe.
  readonly property int probeSeconds: 5
  property bool probing: false
  property string probeResult: ""         // "" · "picked" · "none" · "failed"
  property bool probeIncludeTest: false   // solo las pruebas (IPC): el ratón falso también cuenta

  function startProbe(includeTest) {
    if (probing || !settingsLoaded) return false
    probing = true
    probeResult = ""
    probeIncludeTest = includeTest === true
    if (engineProc.running) stopEngine()
    else runProbe()
    return true
  }

  function runProbe() {
    probeProc.exec(["python3", "-E", "-s", enginePath, "--probe", String(probeSeconds)]
                   .concat(probeIncludeTest ? ["--include-test"] : []))
  }

  Process {
    id: probeProc
    stdout: StdioCollector { onStreamFinished: root.onProbeOutput(text) }
  }

  function onProbeOutput(text) {
    var pick, noAccess = 0
    try { const out = JSON.parse(text); pick = out.pick; noAccess = Number(out.noAccess) || 0 } catch (e) { pick = undefined }
    probing = false
    if (pick && typeof pick.name === "string") {
      probeResult = "picked"
      var next = JSON.parse(JSON.stringify(settings))
      next.devices = [{ name: pick.name, phys: typeof pick.phys === "string" ? pick.phys : "" }]
      writeSettings(Settings.normalize(next))
    } else {
      probeResult = pick === undefined ? "failed" : noAccess > 0 ? "noAccess" : "none"
      reconcile()
    }
    log("probe " + probeResult)
  }

  // ------------------------------------ atajo de emergencia desde la ventana (C5)
  // Antes de guardarlo se mira en `hyprctl binds` que no lo use otra cosa: si lo usa, se queda el
  // anterior (si no, shortcutLua soltaría el viejo y no pondría el nuevo: sin freno de emergencia).
  property string shortcutNote: ""        // "" · "taken" · "failed" · "noModifier" · "invalid"
  property string shortcutNoteChord: ""
  property string shortcutPending: ""

  function setEmergencyShortcut(chord) {
    var why = Shortcut.emergencyProblem(chord)
    shortcutNote = why
    shortcutNoteChord = Shortcut.normChord(chord) || ""
    if (why) return why
    if (!settingsLoaded || checkProc.running) return "busy"
    shortcutPending = shortcutNoteChord
    checkProc.exec(["hyprctl", "binds", "-j"])
    return ""
  }

  Process {
    id: checkProc
    stdout: StdioCollector { onStreamFinished: root.onShortcutCheck(text) }
  }

  function onShortcutCheck(text) {
    var c = shortcutPending
    shortcutPending = ""
    var owners = Shortcut.bindOwners(text)
    if (!owners) { shortcutNote = "failed"; return }
    if (owners[c] && owners[c].foreign > 0) { shortcutNote = "taken"; return }
    shortcutNote = ""
    if (c === Shortcut.normChord(settings.emergencyShortcut)) return
    var next = JSON.parse(JSON.stringify(settings))
    next.emergencyShortcut = c
    writeSettings(Settings.normalize(next))
    applyShortcut()
  }

  // --------------------------------------- clases de las ventanas abiertas (C4, C5)
  // Para elegir la app de una regla o las apps excluidas sin escribir nada.
  property var openClasses: []
  function refreshClasses() { if (!classesProc.running) classesProc.running = true }

  Process {
    id: classesProc
    command: ["hyprctl", "clients", "-j"]
    stdout: StdioCollector {
      onStreamFinished: {
        var seen = {}, out = []
        try {
          var list = JSON.parse(text)
          for (var i = 0; i < list.length; i++) {
            var c = list[i] && typeof list[i]["class"] === "string" ? list[i]["class"] : ""
            if (!c || c.length > 120 || c.indexOf("org.quickshell") === 0 || seen[c]) continue
            seen[c] = true
            out.push(c)
          }
        } catch (e) {}
        out.sort()
        root.openClasses = out
      }
    }
  }

  // ------------------------------------------- apps instaladas (M7.T2.S1, D2)
  // `engine/main.py --apps`: [{name, class}] de los .desktop. Se relee al abrir la ventana (una app
  // recién instalada aparece sin reiniciar nada).
  property var installedApps: []
  function refreshApps() { if (!appsProc.running) appsProc.exec(["python3", "-E", "-s", enginePath, "--apps"]) }

  Process {
    id: appsProc
    stdout: StdioCollector {
      onStreamFinished: {
        var out = []
        try {
          var list = JSON.parse(text)
          for (var i = 0; i < list.length && out.length < 1000; i++) {
            var a = list[i]
            if (a && typeof a.name === "string" && typeof a["class"] === "string" && a.name && a["class"])
              out.push({ name: a.name.slice(0, 80), "class": a["class"].slice(0, 120) })
          }
        } catch (e) {}
        root.installedApps = out
      }
    }
  }

  // ------------------------------------------------- ventana de ajustes (M7)
  readonly property int settingsWidth: 900
  readonly property int settingsHeight: 640
  property bool settingsOpen: false
  function openSettings() { settingsOpen = true; settingsFocusTimer.restart(); refreshApps() }
  function closeSettings() { settingsOpen = false }
  // Hyprland la coloca a su aire: tras mostrarse se le da tamaño, se centra y se enfoca.
  Timer {
    id: settingsFocusTimer
    interval: 250
    onTriggered: Quickshell.execDetached(["hyprctl", "eval", Shortcut.focusSettingsLua(root.settingsWidth, root.settingsHeight)])
  }

  SettingsWindow {
    service: root
    strings: strings
    implicitWidth: root.settingsWidth
    implicitHeight: root.settingsHeight
    visible: root.settingsOpen
    onVisibleChanged: if (!visible) root.settingsOpen = false
  }

  function openGestures() { Quickshell.execDetached(["omarchy-launch-editor", gesturesPath]) }
  function openLog() { Quickshell.execDetached(["omarchy-launch-editor", logPath]) }

  // --------------------------------------------------------------------- IPC
  // omarchy-shell leninzapata.super-mouse-gestures <fn> — también la puerta de las autopruebas.
  Commons.ShellIpc {
    target: root.pluginId

    function state(): string {
      return JSON.stringify({
        version: root.manifest && root.manifest.version ? root.manifest.version : "",
        settingsLoaded: root.settingsLoaded,
        storageError: root.storageError,
        settingsBroken: root.settingsBroken,
        enabled: root.settings.enabled,
        devices: root.settings.devices,
        running: engineProc.running,
        pid: engineProc.running ? engineProc.processId : 0,
        ready: root.engineReady,
        lastError: root.lastError,
        lastNotice: root.lastNotice,
        shortcut: root.appliedShortcuts,
        shortcutConflict: root.shortcutConflict,
        lastEvent: root.lastEvent,
        eventCount: root.eventCount,
        settingsOpen: root.settingsOpen,
        paused: root.paused,
        pauseOwners: root.pauseOwners,
        probing: root.probing,
        probeResult: root.probeResult,
        emergencyShortcut: root.settings.emergencyShortcut,
        shortcutNote: root.shortcutNote,
        passthroughApps: root.settings.passthroughApps,
        language: Commons.I18n.language,
        name: strings.t("plugin.name")
      })
    }

    // Apps instaladas como las ve el editor (D2).
    function apps(): string { return JSON.stringify(root.installedApps) }

    // Reglas como las ve la ventana (para las autopruebas).
    function rules(): string {
      return JSON.stringify({ error: root.gesturesError, rules: root.gesturesDoc ? Rules.flat(root.gesturesDoc) : [] })
    }
    function ruleEnabled(index: string, on: string): string {
      var i = parseInt(index), doc = root.gesturesDoc
      if (!doc || !(i >= 0 && i < doc.rules.length)) return "error: no rule " + index
      return root.setRuleEnabled(i, Rules.fingerprint(doc.rules[i]), on === "true" || on === "on" || on === "1") ? "ok" : "error"
    }

    function openSettings(): string { root.openSettings(); return "ok" }

    // Pausa temporal (E1): la usa Super Keyboard Lock mientras tiene algo bloqueado. `owner` = quién.
    function pause(owner: string): string { return root.pause(owner) ? "paused" : "error: bad owner" }
    function resume(owner: string): string { return root.resume(owner) ? (root.paused ? "still paused" : "resumed") : "error: bad owner" }

    // Elegir el ratón (C5). "test" = cuenta también el ratón falso de las pruebas.
    function probe(mode: string): string { return root.startProbe(mode === "test") ? "ok" : "busy" }
    // Atajo de emergencia (C5): "" = se está comprobando; si no, por qué no vale.
    function setShortcut(chord: string): string { var why = root.setEmergencyShortcut(chord); return why || "ok" }
    function closeSettings(): string { root.closeSettings(); return "ok" }

    function toggle(): string {
      if (!root.settingsLoaded) return "error: settings not loaded"
      root.saveEnabled(!root.settings.enabled)
      return root.settings.enabled ? "on" : "off"
    }

    function setEnabled(on: string): string {
      if (!root.settingsLoaded) return "error: settings not loaded"
      root.saveEnabled(on === "true" || on === "on" || on === "1")
      return root.settings.enabled ? "on" : "off"
    }
  }
}
