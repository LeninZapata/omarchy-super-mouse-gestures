import QtQuick
import Quickshell
import qs.Commons
import qs.Commons as Commons
import qs.Ui
import "Settings.js" as Settings
import "Rules.js" as Rules

// Ventana de ajustes (M7.T1), con la piel de super-workspace-lock: pestañas, tarjetas de ajuste
// y pie de teclas. No guarda nada por sí misma: cada cambio va al servicio (setSetting /
// saveEnabled), que normaliza, escribe settings.json y relanza el motor si hace falta.
// Sin campos de texto (decisión de la C): los números van con −/+.
FloatingWindow {
  id: win

  property var service: null
  property var strings: null

  // ------------------------------------------------------------------ tema
  readonly property color bg: Commons.Color.menu.background
  readonly property color fg: Commons.Color.menu.text
  readonly property color accent: Commons.Color.accent
  readonly property color mutedFg: Util.alpha(fg, 0.55)
  readonly property color lineColor: Util.alpha(fg, 0.14)
  readonly property color chipBg: Util.alpha(fg, 0.07)
  // botones principales (nuevo gesto, grabar, capturar, guardar): acento del tema para que se vean primero
  readonly property color primaryFill: Util.alpha(accent, 0.20)
  readonly property string fontFamily: Style.font.menuFamily
  readonly property int margin: Style.spacing.panelPadding
  readonly property real tabUnderline: Math.max(2, Style.space(3))

  // ------------------------------------------------------------------ estado
  readonly property var settings: service ? service.settings : Settings.defaults()
  property string tab: "general"

  // Teclado en dos niveles, como en los hermanos: "list" (pestañas) y "options" (tarjetas).
  property string focusArea: "list"
  property int optCursor: 0
  readonly property var rows: tab === "general"
    ? ["enabled", "device", "passthrough", "emergency", "hudStyle", "hudScale", "hudFailMs", "diagonals", "moveThreshold", "segmentMin", "maxSegments"].filter(function(r) {
        return (r !== "hudScale" || Settings.showsKeys(settings.hudStyle)) && (r !== "hudFailMs" || settings.hudStyle !== "none")
      })
    : tab === "gestures" ? ruleList.map(function(v) { return "rule:" + v.index })
    : ["editJson", "openLog"]
  readonly property string currentRow: focusArea === "options" ? (rows[Math.min(optCursor, rows.length - 1)] || "") : ""

  // Reglas de gestures.json (Rules.js). gesturesRevision sube con cada lectura o escritura.
  readonly property var ruleGroups: { var r = service ? service.gesturesRevision : 0; return service && service.gesturesDoc ? Rules.groups(service.gesturesDoc) : [] }
  readonly property var ruleList: { var r = service ? service.gesturesRevision : 0; return service && service.gesturesDoc ? Rules.flat(service.gesturesDoc) : [] }
  readonly property string gesturesError: service ? service.gesturesError : ""
  // Borrar pide dos pasos: el primero arma (el botón cambia a «¿Borrar?»), el segundo borra.
  property int armedDelete: -1
  // Editor de una regla (RuleEditor.qml) abierto en lugar de la lista.
  property bool editing: false
  function openEditor(index) { armedDelete = -1; editing = true; editor.open(index) }
  function closeEditor() { editing = false; keys.forceActiveFocus() }
  onCurrentRowChanged: armedDelete = -1

  // Nombre de la app instalada para el encabezado de su grupo (D3): «Google Chrome», no «google-chrome».
  readonly property var appNames: {
    var out = {}, list = service ? service.installedApps : []
    for (var i = 0; i < list.length; i++) out[Rules.appKey(Rules.appPattern(list[i]["class"]))] = list[i].name
    return out
  }

  function ruleAt(index) {
    for (var i = 0; i < ruleList.length; i++) if (ruleList[i].index === index) return ruleList[i]
    return null
  }
  function actionText(v) {
    if (v.actionKind === "builtin") { var k = "action." + v.actionValue, s = t(k); return s === k ? v.actionValue : s }
    if (v.actionKind === "shortcut") return t("rule.keys").arg(v.actionValue)
    if (v.actionKind === "argv") return t("rule.command").arg(v.actionValue)
    return t("rule.unknown")
  }
  function toggleRule(v, on) { if (service && v) service.setRuleEnabled(v.index, v.key, on) }
  function pressDelete(v) {
    if (!service || !v) return
    if (armedDelete !== v.index) { armedDelete = v.index; return }
    armedDelete = -1
    service.deleteRule(v.index, v.key)
  }
  // ---- sección Ratón (C5)
  // Apps excluidas: las abiertas ahora + las que ya están en la lista aunque no estén abiertas.
  readonly property var passChoices: {
    var list = [], have = {}
    var open = service ? service.openClasses : []
    for (var i = 0; i < open.length; i++) {
      var p = Rules.appPattern(open[i])
      if (have[p.toLowerCase()]) continue
      have[p.toLowerCase()] = true
      list.push({ pattern: p, label: open[i] })
    }
    var cur = settings.passthroughApps || []
    for (var j = 0; j < cur.length; j++) if (!have[cur[j].toLowerCase()]) list.push({ pattern: cur[j], label: Rules.appLabel(cur[j]) })
    return list
  }
  property int passCursor: 0
  // Dentro de un Chip, `win` es la propiedad del Chip (null al nacer): ahí se usa `self`.
  readonly property var self: win
  function togglePass(pattern) { set("passthroughApps", Settings.toggledApps(settings.passthroughApps, pattern)) }

  // Capturar el atajo de emergencia: la próxima combinación con tecla va al servicio, que mira
  // si está libre antes de guardarla.
  property bool capturingShortcut: false
  function captureShortcut() { if (service) service.shortcutNote = ""; capturingShortcut = true; keys.forceActiveFocus() }

  function deviceText() {
    if (service && service.probing) return t("card.device.listening").arg(service.probeSeconds)
    var r = service ? service.probeResult : ""
    if (r === "none" || r === "failed") return t("card.device." + r)
    if (r === "noAccess") return t("card.device.noAccess").arg(service.setupCommand.replace(Quickshell.env("HOME"), "~"))
    var d = settings.devices
    return d && d.length ? d.map(function(x) { return x.name }).join(", ") : t("card.device.empty")
  }

  function emergencyText() {
    if (capturingShortcut) return t("card.emergency.capturing")
    var note = service ? service.shortcutNote : ""
    if (note === "taken") return t("card.emergency.taken").arg(service.shortcutNoteChord)
    if (note) return t("card.emergency." + note)
    if (service && service.shortcutConflict) return t("card.emergency.conflict").arg(service.shortcutConflict)
    return t("card.emergency.desc")
  }

  function currentRule() { return currentRow.indexOf("rule:") === 0 ? ruleAt(parseInt(currentRow.slice(5))) : null }

  title: t("settings.title")
  color: bg

  function t(key) { return strings ? strings.t(key) : key }

  function cycle(list, current, dir) {
    var i = list.indexOf(current)
    return list[Math.max(0, Math.min(list.length - 1, (i === -1 ? 0 : i) + dir))]
  }

  function set(key, value) { if (service) service.setSetting(key, value) }
  function stepKey(key, dir) { set(key, Settings.step(key, settings[key], dir)) }

  function formatValue(key, v) {
    if (key === "hudFailMs") return t("unit.seconds").arg(Commons.I18n.formatNumber(v / 1000, 1))
    if (key === "hudScale") return t("unit.percent").arg(Commons.I18n.formatNumber(v))
    if (key === "maxSegments") return Commons.I18n.formatNumber(v)
    return t("unit.px").arg(Commons.I18n.formatNumber(v))
  }


  // ←/→ sobre la tarjeta actual: lo mismo que los botones.
  function changeRow(dir) {
    var r = currentRow
    if (r.indexOf("rule:") === 0) toggleRule(currentRule(), dir > 0)
    else if (r === "enabled") { if (service && service.settingsLoaded) service.saveEnabled(dir > 0) }
    else if (r === "hudStyle") set("hudStyle", cycle(Settings.HUD_STYLES, settings.hudStyle, dir))
    else if (r === "diagonals") set("diagonals", dir > 0)
    else if (r === "passthrough") passCursor = Math.max(0, Math.min(passChoices.length - 1, passCursor + dir))
    else if (r !== "" && Settings.EDITABLE.indexOf(r) >= 0) stepKey(r, dir)
  }

  // Enter: lo que abre algo.
  function activateRow() {
    if (!service) return
    if (currentRow.indexOf("rule:") === 0) {
      var v = currentRule()
      if (armedDelete >= 0) pressDelete(v)
      else if (v && v.actionKind !== "argv" && v.actionKind !== "unknown") openEditor(v.index)
    }
    else if (currentRow === "device") service.startProbe(false)
    else if (currentRow === "passthrough") { var c = passChoices[Math.min(passCursor, passChoices.length - 1)]; if (c) togglePass(c.pattern) }
    else if (currentRow === "emergency") captureShortcut()
    else if (currentRow === "editJson") service.openGestures()
    else if (currentRow === "openLog") service.openLog()
  }

  function generalHints() {
    var r = currentRow
    var mid = r === "device" ? [{ keys: "enter", hint: "hint.detect" }]
      : r === "passthrough" ? [{ keys: "←/→", hint: "hint.choose" }, { keys: "enter", hint: "hint.toggleApp" }]
      : r === "emergency" ? [{ keys: "enter", hint: "hint.capture" }]
      : [{ keys: "←/→", hint: "hint.change" }]
    return [{ keys: "↑/↓", hint: "hint.move" }].concat(mid).concat([{ keys: "esc", hint: "hint.back" }])
  }

  // Pestañas en el orden en que se ven; ←/→ dan la vuelta.
  readonly property var tabs: [{ id: "gestures", icon: "\u{F07CB}", label: "tab.gestures" },
                               { id: "general", icon: "󰒓", label: "tab.general" },
                               { id: "advanced", icon: "\u{F05B7}", label: "tab.advanced" }]
  function nextTab(step) {
    var i = tabs.findIndex(function(t) { return t.id === tab })
    return tabs[(i + step + tabs.length) % tabs.length].id
  }

  function enterOptions() { focusArea = "options"; optCursor = 0 }
  function backToList() { focusArea = "list"; keys.forceActiveFocus() }

  onTabChanged: { if (editing) editor.close(); capturingShortcut = false; focusArea = "list"; optCursor = 0; if (service) service.refreshClasses() }
  onVisibleChanged: {
    capturingShortcut = false
    if (!visible) { if (editing) editor.close(); return }
    if (service) { service.refreshClasses(); service.shortcutNote = ""; service.probeResult = "" }
    passCursor = 0
    tab = "general"
    focusArea = "list"
    optCursor = 0
    Qt.callLater(function() { keys.forceActiveFocus() })
  }

  // Un número con −/+ (la tarjeta lo pone a la derecha).
  component Stepper: Row {
    id: stepper
    required property string key
    spacing: Style.space(6)
    Button { objectName: stepper.key + "Minus"; text: "−"; bordered: true; fontFamily: win.fontFamily; onClicked: win.stepKey(stepper.key, -1) }
    Text {
      anchors.verticalCenter: parent.verticalCenter
      width: Style.space(70)
      horizontalAlignment: Text.AlignHCenter
      textFormat: Text.PlainText
      text: win.formatValue(stepper.key, win.settings[stepper.key])
      color: win.fg; font.family: win.fontFamily; font.pixelSize: Style.font.body; font.bold: true
    }
    Button { objectName: stepper.key + "Plus"; text: "+"; bordered: true; fontFamily: win.fontFamily; onClicked: win.stepKey(stepper.key, 1) }
  }

  // ------------------------------------------------------------------ vista
  Item {
    id: keys
    anchors.fill: parent
    focus: true

    Keys.onPressed: function(event) {
      if (win.editing) return            // el editor se queda con sus teclas; lo demás no hace nada
      if (win.capturingShortcut) {
        // Esc cancela; una combinación con tecla (no solo modificadores) va al servicio.
        if (event.key === Qt.Key_Escape) win.capturingShortcut = false
        else {
          var chord = editor.chordFromEvent(event)
          if (chord) { win.capturingShortcut = false; win.service.setEmergencyShortcut(chord) }
        }
        event.accepted = true
        return
      }
      if (event.key === Qt.Key_N && win.tab === "gestures" && win.gesturesError === "") { win.openEditor(-1); event.accepted = true; return }
      var up = event.key === Qt.Key_Up, down = event.key === Qt.Key_Down
      var left = event.key === Qt.Key_Left, right = event.key === Qt.Key_Right
      var enter = event.key === Qt.Key_Return || event.key === Qt.Key_Enter
      if (win.focusArea === "options") {
        // nivel opciones: ↑/↓ tarjeta · ←/→ valor · enter abrir · esc volver
        if (event.key === Qt.Key_Escape) { if (win.armedDelete >= 0) win.armedDelete = -1; else win.backToList() }
        else if (up || down) win.optCursor = Math.max(0, Math.min(win.rows.length - 1, win.optCursor + (up ? -1 : 1)))
        else if (left || right) win.changeRow(left ? -1 : 1)
        else if (enter) win.activateRow()
        else if (event.key === Qt.Key_Delete && win.currentRule()) win.pressDelete(win.currentRule())
        else return
      } else {
        // nivel pestañas: ←/→ pestaña · enter o ↓ opciones · esc cerrar
        if (event.key === Qt.Key_Escape) win.service.closeSettings()
        else if (left || right) win.tab = win.nextTab(left ? -1 : 1)
        else if (enter || down) win.enterOptions()
        else return
      }
      event.accepted = true
    }

    MouseArea { anchors.fill: parent; onClicked: keys.forceActiveFocus() }

    Column {
      anchors.fill: parent
      anchors.margins: win.margin
      spacing: Style.space(14)

      // ---- cabecera: pestañas con icono y subrayado de acento
      Item {
        id: tabBar
        width: parent.width
        height: Style.space(40)

        Row {
          anchors.left: parent.left
          anchors.top: parent.top
          anchors.bottom: parent.bottom
          spacing: Style.space(6)

          Repeater {
            model: win.tabs
            Item {
              required property var modelData
              readonly property bool active: win.tab === modelData.id
              objectName: "tab-" + modelData.id
              width: tabLabel.implicitWidth + Style.space(24)
              height: parent.height
              Text {
                id: tabLabel
                anchors.centerIn: parent
                anchors.verticalCenterOffset: -Style.space(2)
                textFormat: Text.PlainText
                text: modelData.icon + "  " + win.t(modelData.label)
                color: parent.active || tabMouse.containsMouse ? win.accent : win.mutedFg
                font.family: win.fontFamily
                font.pixelSize: Style.font.body
                font.bold: parent.active
              }
              Rectangle {
                anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
                height: win.tabUnderline; radius: height / 2
                color: win.accent
                visible: parent.active
              }
              MouseArea {
                id: tabMouse
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: { win.tab = modelData.id; keys.forceActiveFocus() }
              }
            }
          }
        }

        Text {
          anchors.right: parent.right
          anchors.rightMargin: Style.space(6)
          anchors.verticalCenter: parent.verticalCenter
          textFormat: Text.PlainText
          text: "\u{F07CB}  " + win.t("plugin.name")
          color: win.mutedFg
          font.family: win.fontFamily
          font.pixelSize: Style.font.caption
        }

        Rectangle {
          anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
          height: Style.normalBorderWidth
          color: win.lineColor
        }
      }

      // ---- contenido
      Item {
        id: body
        width: parent.width
        height: parent.height - tabBar.height - footer.height - 2 * Style.space(14)

        // ================= pestaña Gestos (la lista de reglas llega en C3)
        RuleEditor {
          id: editor
          anchors.fill: parent
          visible: win.tab === "gestures" && win.editing
          win: win
          service: win.service
          onClosed: win.closeEditor()
        }

        Flickable {
          anchors.fill: parent
          visible: win.tab === "gestures" && !win.editing
          contentHeight: gesturesCol.implicitHeight
          clip: true
          boundsBehavior: Flickable.StopAtBounds

          Column {
            id: gesturesCol
            width: parent.width
            spacing: Style.space(8)

            Item {
              width: parent.width
              height: Math.max(introText.implicitHeight, newButton.height) + Style.space(4)
              Text {
                id: introText
                anchors.left: parent.left
                anchors.right: newButton.left
                anchors.rightMargin: Style.space(12)
                anchors.verticalCenter: parent.verticalCenter
                textFormat: Text.PlainText
                text: win.gesturesError ? win.t("rules.error." + win.gesturesError) : win.ruleList.length === 0 ? win.t("rules.empty") : win.t("rules.intro")
                color: win.gesturesError ? Commons.Color.urgent : win.mutedFg
                font.family: win.fontFamily
                font.pixelSize: Style.font.caption
                wrapMode: Text.WordWrap
              }
              Button {
                id: newButton
                objectName: "newRule"
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                text: "+  " + win.t("rules.new")
                bordered: true
                foreground: win.accent; background: win.primaryFill
                enabled: win.gesturesError === ""
                opacity: enabled ? 1 : 0.45
                fontFamily: win.fontFamily
                onClicked: win.openEditor(-1)
              }
            }

            Repeater {
              model: win.ruleGroups
              Column {
                id: group
                required property var modelData
                width: gesturesCol.width
                spacing: Style.space(8)

                PanelSectionHeader {
                  text: (group.modelData.app === null ? win.t("rules.global")
                         : win.appNames[Rules.appKey(group.modelData.app)] || group.modelData.appLabel).toUpperCase()
                  foreground: win.fg; fontFamily: win.fontFamily; topPadding: Style.space(6)
                }

                Repeater {
                  model: group.modelData.items
                  SettingCard {
                    id: ruleCard
                    required property var modelData
                    readonly property bool armed: win.armedDelete === modelData.index
                    objectName: "rule-" + modelData.index
                    width: group.width
                    opacity: modelData.enabled ? 1 : 0.55
                    lead: modelData.arrows
                    title: modelData.label || win.actionText(modelData)
                    description: (modelData.label ? win.actionText(modelData) : "")
                                 + (modelData.actionKind === "argv" ? (modelData.label ? " · " : "") + win.t("rule.argvNote") : "")
                    hasCursor: win.currentRow === "rule:" + modelData.index
                    fontFamily: win.fontFamily
                    ButtonGroup {
                      focusable: false
                      options: [{ value: "off", label: win.t("rule.off") }, { value: "on", label: win.t("rule.on") }]
                      value: ruleCard.modelData.enabled ? "on" : "off"
                      foreground: win.fg; background: win.bg; accent: win.accent; fontFamily: win.fontFamily; fontSize: Style.font.caption
                      onChanged: function(v) { win.toggleRule(ruleCard.modelData, v === "on") }
                    }
                    Button {
                      objectName: "edit-" + ruleCard.modelData.index
                      visible: ruleCard.modelData.actionKind !== "argv" && ruleCard.modelData.actionKind !== "unknown"
                      text: win.t("rule.edit")
                      bordered: true
                      fontFamily: win.fontFamily
                      onClicked: win.openEditor(ruleCard.modelData.index)
                    }
                    Button {
                      objectName: "delete-" + ruleCard.modelData.index
                      text: ruleCard.armed ? win.t("rule.confirmDelete") : win.t("rule.delete")
                      bordered: true
                      foreground: ruleCard.armed ? Commons.Color.urgent : win.fg
                      fontFamily: win.fontFamily
                      onClicked: win.pressDelete(ruleCard.modelData)
                    }
                  }
                }
              }
            }
          }
        }

        // ================= pestaña Avanzado: los archivos (gestures.json a mano, log del motor)
        Flickable {
          anchors.fill: parent
          visible: win.tab === "advanced"
          contentHeight: advancedCol.implicitHeight
          clip: true
          boundsBehavior: Flickable.StopAtBounds

          Column {
            id: advancedCol
            width: parent.width
            spacing: Style.space(8)

            PanelSectionHeader { text: win.t("section.files").toUpperCase(); foreground: win.fg; fontFamily: win.fontFamily; topPadding: 0 }

            SettingCard {
              width: parent.width
              title: win.t("card.json")
              description: win.t("card.json.desc")
              hasCursor: win.currentRow === "editJson"
              fontFamily: win.fontFamily
              Button { objectName: "editJson"; text: win.t("settings.editJson"); bordered: true; fontFamily: win.fontFamily; onClicked: win.service.openGestures() }
            }

            SettingCard {
              width: parent.width
              title: win.t("card.log")
              description: win.t("card.log.desc")
              hasCursor: win.currentRow === "openLog"
              fontFamily: win.fontFamily
              Button { objectName: "openLog"; text: win.t("settings.openLog"); bordered: true; fontFamily: win.fontFamily; onClicked: win.service.openLog() }
            }
          }
        }

        // ================= pestaña General
        Flickable {
          anchors.fill: parent
          visible: win.tab === "general"
          contentHeight: generalCol.implicitHeight
          clip: true
          boundsBehavior: Flickable.StopAtBounds

          Column {
            id: generalCol
            width: parent.width
            spacing: Style.space(8)

            Text {
              width: parent.width
              textFormat: Text.PlainText
              text: win.t("general.intro")
              color: win.mutedFg
              font.family: win.fontFamily
              font.pixelSize: Style.font.caption
              wrapMode: Text.WordWrap
              bottomPadding: Style.space(4)
            }

            SettingCard {
              width: parent.width
              title: win.t("card.enabled")
              description: win.service && win.service.paused ? win.t("card.enabled.paused")
                           : win.t(win.settings.devices.length ? "card.enabled.desc" : "card.enabled.noDevice")
              hasCursor: win.currentRow === "enabled"
              fontFamily: win.fontFamily
              ButtonGroup {
                objectName: "enabledGroup"
                focusable: false
                options: [{ value: "off", label: win.t("settings.off") }, { value: "on", label: win.t("settings.on") }]
                value: win.settings.enabled ? "on" : "off"
                foreground: win.fg; background: win.bg; accent: win.accent; fontFamily: win.fontFamily; fontSize: Style.font.caption
                onChanged: function(v) { if (win.service && win.service.settingsLoaded) win.service.saveEnabled(v === "on") }
              }
            }

            // ---- Ratón (C5): cuál, dónde no, y el freno de emergencia
            PanelSectionHeader { text: win.t("section.mouse").toUpperCase(); foreground: win.fg; fontFamily: win.fontFamily; topPadding: Style.space(10) }

            SettingCard {
              width: parent.width
              title: win.t("card.device")
              description: win.deviceText()
              hasCursor: win.currentRow === "device"
              fontFamily: win.fontFamily
              Button {
                objectName: "detectButton"
                text: win.service && win.service.probing ? win.t("settings.listening") : win.t("settings.detect")
                bordered: true
                enabled: !(win.service && win.service.probing)
                opacity: enabled ? 1 : 0.6
                fontFamily: win.fontFamily
                onClicked: win.service.startProbe(false)
              }
            }

            SettingCard {
              width: parent.width
              below: true
              title: win.t("card.passthrough")
              description: win.t("card.passthrough.desc")
              hasCursor: win.currentRow === "passthrough"
              fontFamily: win.fontFamily
              Flow {
                width: generalCol.width - 2 * Style.spacing.rowPaddingX
                spacing: Style.space(6)
                Repeater {
                  model: win.passChoices
                  Chip {
                    required property var modelData
                    required property int index
                    objectName: "pass-" + modelData.label
                    win: self
                    text: modelData.label
                    selected: (self.settings.passthroughApps || []).some(function(p) { return p.toLowerCase() === modelData.pattern.toLowerCase() })
                    hasCursor: self.currentRow === "passthrough" && self.passCursor === index
                    onClicked: self.togglePass(modelData.pattern)
                  }
                }
              }
            }

            SettingCard {
              width: parent.width
              title: win.t("card.emergency")
              description: win.emergencyText()
              hasCursor: win.currentRow === "emergency" || win.capturingShortcut
              fontFamily: win.fontFamily
              Rectangle {
                anchors.verticalCenter: parent.verticalCenter
                radius: Style.space(3)
                color: win.capturingShortcut ? Util.alpha(win.accent, 0.16) : win.chipBg
                width: emergencyChord.implicitWidth + Style.space(16)
                height: Style.space(28)
                Text {
                  id: emergencyChord
                  anchors.centerIn: parent
                  textFormat: Text.PlainText
                  text: win.capturingShortcut ? win.t("editor.pressKeys") : win.settings.emergencyShortcut
                  color: win.capturingShortcut ? win.accent : win.fg
                  font.family: win.fontFamily
                  font.pixelSize: Style.font.caption
                  font.bold: true
                }
              }
              Button {
                objectName: "captureShortcut"
                visible: !win.capturingShortcut
                text: win.t("editor.capture")
                bordered: true
                fontFamily: win.fontFamily
                onClicked: win.captureShortcut()
              }
            }

            PanelSectionHeader { text: win.t("section.screen").toUpperCase(); foreground: win.fg; fontFamily: win.fontFamily; topPadding: Style.space(10) }

            SettingCard {
              width: parent.width
              title: win.t("card.hudStyle")
              description: win.t("card.hudStyle.desc")
              hasCursor: win.currentRow === "hudStyle"
              fontFamily: win.fontFamily
              ButtonGroup {
                objectName: "hudStyleGroup"
                focusable: false
                options: [{ value: "none", label: win.t("hud.none") }, { value: "keys", label: win.t("hud.keys") },
                          { value: "trail", label: win.t("hud.trail") }, { value: "both", label: win.t("hud.both") }]
                value: win.settings.hudStyle
                foreground: win.fg; background: win.bg; accent: win.accent; fontFamily: win.fontFamily; fontSize: Style.font.caption
                onChanged: function(v) { win.set("hudStyle", v) }
              }
            }

            SettingGroup {
              width: parent.width
              visible: win.settings.hudStyle !== "none"
              lineColor: win.lineColor

              SettingCard {
                width: parent.width
                visible: Settings.showsKeys(win.settings.hudStyle)
                title: win.t("card.hudScale")
                description: win.t("card.hudScale.desc")
                hasCursor: win.currentRow === "hudScale"
                fontFamily: win.fontFamily
                Stepper { key: "hudScale" }
              }

              SettingCard {
                width: parent.width
                title: win.t("card.hudFailMs")
                description: win.t("card.hudFailMs.desc")
                hasCursor: win.currentRow === "hudFailMs"
                fontFamily: win.fontFamily
                Stepper { key: "hudFailMs" }
              }
            }

            PanelSectionHeader { text: win.t("section.recognize").toUpperCase(); foreground: win.fg; fontFamily: win.fontFamily; topPadding: Style.space(10) }

            SettingCard {
              width: parent.width
              title: win.t("card.diagonals")
              description: win.t("card.diagonals.desc")
              hasCursor: win.currentRow === "diagonals"
              fontFamily: win.fontFamily
              ButtonGroup {
                objectName: "diagonalsGroup"
                focusable: false
                options: [{ value: "off", label: win.t("rule.off") }, { value: "on", label: win.t("rule.on") }]
                value: win.settings.diagonals ? "on" : "off"
                foreground: win.fg; background: win.bg; accent: win.accent; fontFamily: win.fontFamily; fontSize: Style.font.caption
                onChanged: function(v) { win.set("diagonals", v === "on") }
              }
            }

            SettingCard {
              width: parent.width
              title: win.t("card.moveThreshold")
              description: win.t("card.moveThreshold.desc")
              hasCursor: win.currentRow === "moveThreshold"
              fontFamily: win.fontFamily
              Stepper { key: "moveThreshold" }
            }

            SettingCard {
              width: parent.width
              title: win.t("card.segmentMin")
              description: win.t("card.segmentMin.desc")
              hasCursor: win.currentRow === "segmentMin"
              fontFamily: win.fontFamily
              Stepper { key: "segmentMin" }
            }

            SettingCard {
              width: parent.width
              title: win.t("card.maxSegments")
              description: win.t("card.maxSegments.desc")
              hasCursor: win.currentRow === "maxSegments"
              fontFamily: win.fontFamily
              Stepper { key: "maxSegments" }
            }
          }
        }
      }

      // ---- pie: teclas en chips
      Flow {
        id: footer
        width: parent.width
        spacing: Style.space(10)
        Repeater {
          model: win.capturingShortcut ? [{ keys: "esc", hint: "hint.cancel" }]
            : win.editing
            ? (editor.capturing ? [{ keys: "esc", hint: "hint.cancel" }]
               : editor.typing ? [{ keys: "enter", hint: "hint.save" }, { keys: "esc", hint: "hint.leaveField" }]
               : [{ keys: "r", hint: "hint.record" }].concat(editor.draft.kind === "shortcut" ? [{ keys: "c", hint: "hint.capture" }] : [])
                 .concat([{ keys: "enter", hint: "hint.save" }, { keys: "esc", hint: "hint.cancel" }]))
            : win.focusArea === "options"
            ? (win.tab !== "general"
                ? (win.currentRule()
                    ? [{ keys: "↑/↓", hint: "hint.move" }, { keys: "←/→", hint: "hint.onOff" },
                       { keys: "enter", hint: win.armedDelete >= 0 ? "hint.confirmDelete" : "hint.edit" },
                       { keys: "del", hint: "hint.delete" }, { keys: "esc", hint: "hint.back" }]
                    : [{ keys: "↑/↓", hint: "hint.move" }, { keys: "enter", hint: "hint.open" }, { keys: "esc", hint: "hint.back" }])
                : win.generalHints())
            : [{ keys: "enter", hint: "hint.options" }].concat(win.tab === "gestures" ? [{ keys: "n", hint: "hint.new" }] : [])
                .concat([{ keys: "←/→", hint: "hint.switchTab" }, { keys: "esc", hint: "hint.close" }])
          delegate: Row {
            required property var modelData
            spacing: Style.space(4)
            Rectangle {
              radius: Style.space(3)
              color: win.chipBg
              width: keyText.implicitWidth + Style.space(10)
              height: Style.space(18)
              anchors.verticalCenter: parent.verticalCenter
              Text { id: keyText; anchors.centerIn: parent; textFormat: Text.PlainText; text: modelData.keys; color: win.mutedFg; font.family: win.fontFamily; font.pixelSize: Style.font.caption }
            }
            Text { anchors.verticalCenter: parent.verticalCenter; textFormat: Text.PlainText; text: win.t(modelData.hint); color: win.mutedFg; font.family: win.fontFamily; font.pixelSize: Style.font.caption }
          }
        }
      }
    }
  }
}
