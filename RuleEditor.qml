import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui
import "Rules.js" as Rules

// Editor de una regla (M7.T1.S2, S6 · corte C4), dentro de la pestaña Gestos. Sin campos de texto:
// el gesto se GRABA dibujándolo (service.startRecording → gestureRecorded), la app se elige de las
// ventanas abiertas (o Global), la acción del catálogo o pulsando el atajo. Guarda el servicio
// (saveRule), que vuelve a comprobar duplicados y que la regla no cambió por debajo.
Item {
  id: ed

  property var win: null                  // la ventana: textos, colores, fuente
  property var service: null

  property int editIndex: -1              // -1 = nueva
  property string editKey: ""             // Rules.fingerprint de la regla al abrir
  property var draft: Rules.draftOf(null)
  property bool capturing: false          // esperando que se pulse el atajo
  property string recordNote: ""          // "" · "engineOff" · "invalid"
  property string saveError: ""           // lo que contestó saveRule la última vez
  readonly property var openClasses: service ? service.openClasses : []

  signal closed()

  readonly property bool recording: service ? service.recording : false
  readonly property bool typing: descField.activeFocus     // escribiendo la descripción: R y C son letras
  readonly property string problem: service && service.gesturesDoc ? Rules.check(service.gesturesDoc, draft, editIndex) : "file"

  function t(k) { return win ? win.t(k) : k }

  // Abrir: regla existente (index ≥ 0) o nueva.
  function open(index) {
    var doc = service ? service.gesturesDoc : null
    var rule = doc && index >= 0 && index < doc.rules.length ? doc.rules[index] : null
    editIndex = rule ? index : -1
    editKey = rule ? Rules.fingerprint(rule) : ""
    draft = Rules.draftOf(rule)
    descField.text = draft.description
    capturing = false
    recordNote = ""
    saveError = ""
    if (service) service.refreshClasses()
    forceActiveFocus()
  }

  function setDraft(field, value) {
    var d = JSON.parse(JSON.stringify(draft))
    d[field] = value
    draft = d
    saveError = ""
  }

  function record() {
    if (recording) { service.cancelRecording(); return }
    capturing = false
    recordNote = service && service.startRecording() ? "" : "engineOff"
  }

  function save() {
    if (problem !== "") return
    var why = service.saveRule(editIndex, editKey, draft)
    if (why === "") close()
    else saveError = why
  }

  function close() {
    if (recording) service.cancelRecording()
    capturing = false
    closed()
  }

  // Tecla pulsada → nombre que entiende Hyprland (xkb). TAB ya se usa así en las reglas de Lenin;
  // el resto con su nombre xkb exacto. Esc no se captura: cancela.
  function keyName(event) {
    var k = event.key
    if (k >= Qt.Key_A && k <= Qt.Key_Z) return String.fromCharCode(k)
    if (k >= Qt.Key_0 && k <= Qt.Key_9) return String.fromCharCode(k)
    if (k >= Qt.Key_F1 && k <= Qt.Key_F12) return "F" + (k - Qt.Key_F1 + 1)
    var names = {}
    names[Qt.Key_Tab] = "TAB"; names[Qt.Key_Backtab] = "TAB"; names[Qt.Key_Space] = "space"
    names[Qt.Key_Return] = "Return"; names[Qt.Key_Enter] = "Return"; names[Qt.Key_Backspace] = "BackSpace"
    names[Qt.Key_Delete] = "Delete"; names[Qt.Key_Insert] = "Insert"; names[Qt.Key_Home] = "Home"; names[Qt.Key_End] = "End"
    names[Qt.Key_PageUp] = "Page_Up"; names[Qt.Key_PageDown] = "Page_Down"
    names[Qt.Key_Left] = "Left"; names[Qt.Key_Right] = "Right"; names[Qt.Key_Up] = "Up"; names[Qt.Key_Down] = "Down"
    return names[k] || ""
  }

  function chordFromEvent(event) {
    var mods = []
    if (event.modifiers & Qt.MetaModifier) mods.push("SUPER")
    if (event.modifiers & Qt.ControlModifier) mods.push("CTRL")
    if (event.modifiers & Qt.AltModifier) mods.push("ALT")
    if (event.modifiers & Qt.ShiftModifier) mods.push("SHIFT")
    return Rules.chord(mods, keyName(event))
  }

  Keys.onPressed: function(event) {
    if (capturing) {
      if (event.key === Qt.Key_Escape) capturing = false
      else {
        var c = chordFromEvent(event)
        if (c) { capturing = false; setDraft("value", c) }
      }
      event.accepted = true
      return
    }
    if (event.key === Qt.Key_Escape) { if (recording) service.cancelRecording(); else close() }
    else if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) save()
    else if (event.key === Qt.Key_R && !recording) record()
    else if (event.key === Qt.Key_C && draft.kind === "shortcut") { if (recording) service.cancelRecording(); capturing = true }
    else return
    event.accepted = true
  }

  Connections {
    target: ed.service
    function onGestureRecorded(seq) {
      if (!ed.visible) return
      if (seq === "") ed.recordNote = "invalid"
      else { ed.recordNote = ""; ed.setDraft("sequence", seq) }
    }
  }

  // Opciones del buscador de apps (D3): Global, las abiertas ahora, luego todas las instaladas
  // (`--apps`) y, si la regla tiene una app que no sale en ninguna, esa también. `value` = la regex
  // de la regla ("" = Global). Una app con otra mayúscula es la misma (D1): se queda la de la regla.
  readonly property var appOptions: {
    var installed = service ? service.installedApps : []
    var nameOf = {}
    for (var n = 0; n < installed.length; n++) nameOf[installed[n]["class"].toLowerCase()] = installed[n].name
    var list = [{ value: "", label: t("rules.global"), description: t("editor.appGlobal") }], seen = {}
    function add(pattern, label, desc) {
      var k = Rules.appKey(pattern)
      if (seen[k]) return
      seen[k] = true
      list.push({ value: k === Rules.appKey(draft.app) ? draft.app : pattern, label: label, description: desc })
    }
    for (var i = 0; i < openClasses.length; i++)
      add(Rules.appPattern(openClasses[i]), nameOf[openClasses[i].toLowerCase()] || openClasses[i], t("editor.appOpen").arg(openClasses[i]))
    for (var j = 0; j < installed.length; j++)
      add(Rules.appPattern(installed[j]["class"]), installed[j].name, installed[j]["class"])
    if (draft.app !== null) add(draft.app, Rules.appLabel(draft.app), draft.app)
    return list
  }

  Flickable {
    anchors.fill: parent
    contentHeight: col.implicitHeight
    clip: true
    boundsBehavior: Flickable.StopAtBounds

    Column {
      id: col
      width: parent.width
      spacing: Style.space(8)

      Text {
        width: parent.width
        textFormat: Text.PlainText
        text: ed.t(ed.editIndex < 0 ? "editor.titleNew" : "editor.titleEdit")
        color: ed.win.fg
        font.family: ed.win.fontFamily
        font.pixelSize: Style.font.title
        font.bold: true
        bottomPadding: Style.space(4)
      }

      // ---- el gesto
      SettingCard {
        objectName: "editorGesture"
        width: parent.width
        lead: ed.draft.sequence ? Rules.arrows(ed.draft.sequence) : "—"
        title: ed.t("editor.gesture")
        description: ed.recording ? ed.t("editor.drawNow")
          : ed.recordNote === "engineOff" ? ed.t("editor.engineOff")
          : ed.recordNote === "invalid" ? ed.t("editor.invalid")
          : ed.t(ed.draft.sequence ? "editor.gestureAgain" : "editor.gestureHow")
        hasCursor: ed.recording
        fontFamily: ed.win.fontFamily
        Button {
          objectName: "recordButton"
          text: ed.recording ? ed.t("editor.stop") : ed.t("editor.record")
          bordered: true
          foreground: ed.recording ? Commons.Color.urgent : ed.win.accent
          background: Util.alpha(foreground, 0.20)
          fontFamily: ed.win.fontFamily
          onClicked: ed.record()
        }
      }

      // ---- la app
      SettingCard {
        width: parent.width
        below: true
        title: ed.t("editor.app")
        description: ed.t("editor.appDesc")
        fontFamily: ed.win.fontFamily
        SearchableDropdown {
          id: appPicker
          objectName: "appPicker"
          width: Math.min(col.width - 2 * Style.spacing.rowPaddingX, Style.space(460))
          showLabel: false
          options: ed.appOptions
          value: ed.draft.app === null ? "" : ed.draft.app
          placeholderText: ed.t("editor.appSearch")
          foreground: ed.win.fg; background: ed.win.bg; accent: ed.win.accent; fontFamily: ed.win.fontFamily
          onChanged: function(v) {
            ed.setDraft("app", v === "" ? null : v)
            // Elegir rompe el binding de `value`: se repone, y el foco vuelve al editor (R, C, Enter).
            value = Qt.binding(function() { return ed.draft.app === null ? "" : ed.draft.app })
            ed.forceActiveFocus()
          }
        }
      }

      // ---- la acción
      SettingCard {
        width: parent.width
        title: ed.t("editor.action")
        description: ed.t("editor.actionDesc")
        fontFamily: ed.win.fontFamily
        ButtonGroup {
          objectName: "kindGroup"
          focusable: false
          options: [{ value: "builtin", label: ed.t("editor.kindBuiltin") }, { value: "shortcut", label: ed.t("editor.kindShortcut") }]
          value: ed.draft.kind
          foreground: ed.win.fg; background: ed.win.bg; accent: ed.win.accent; fontFamily: ed.win.fontFamily; fontSize: Style.font.caption
          onChanged: function(v) { if (v !== ed.draft.kind) { ed.capturing = false; ed.draft = { sequence: ed.draft.sequence, app: ed.draft.app, kind: v, value: "" } } }
        }
      }

      SettingGroup {
        width: parent.width
        lineColor: ed.win.lineColor

        SettingCard {
          width: parent.width
          visible: ed.draft.kind === "builtin"
          below: true
          title: ed.t("editor.builtin")
          fontFamily: ed.win.fontFamily
          Flow {
            width: col.width - 2 * Style.spacing.rowPaddingX - Style.space(44)
            spacing: Style.space(6)
            Repeater {
              model: Rules.BUILTINS
              Chip {
                required property string modelData
                win: ed.win
                text: ed.t("action." + modelData)
                selected: ed.draft.value === modelData
                onClicked: ed.setDraft("value", modelData)
              }
            }
          }
        }

        SettingCard {
          width: parent.width
          visible: ed.draft.kind === "shortcut"
          title: ed.t("editor.shortcut")
          description: ed.t("editor.shortcutDesc")
          hasCursor: ed.capturing
          fontFamily: ed.win.fontFamily
          Rectangle {
            anchors.verticalCenter: parent.verticalCenter
            radius: Style.space(3)
            color: ed.capturing ? Util.alpha(ed.win.accent, 0.16) : ed.win.chipBg
            width: chordText.implicitWidth + Style.space(16)
            height: Style.space(28)
            Text {
              id: chordText
              anchors.centerIn: parent
              textFormat: Text.PlainText
              text: ed.capturing ? ed.t("editor.pressKeys") : (ed.draft.value || ed.t("editor.noShortcut"))
              color: ed.capturing ? ed.win.accent : ed.win.fg
              font.family: ed.win.fontFamily
              font.pixelSize: Style.font.caption
              font.bold: true
            }
          }
          Button {
            objectName: "captureButton"
            visible: !ed.capturing
            text: ed.t("editor.capture")
            bordered: true
            foreground: ed.win.accent; background: ed.win.primaryFill
            fontFamily: ed.win.fontFamily
            onClicked: { if (ed.recording) ed.service.cancelRecording(); ed.capturing = true; ed.forceActiveFocus() }
          }
        }
      }

      // ---- descripción (D4): el único campo de texto; opcional
      SettingCard {
        width: parent.width
        below: true
        title: ed.t("editor.description")
        description: ed.t("editor.descriptionDesc")
        hasCursor: descField.activeFocus
        fontFamily: ed.win.fontFamily
        TextField {
          id: descField
          objectName: "descriptionField"
          width: Math.min(col.width - 2 * Style.spacing.rowPaddingX, Style.space(460))
          maximumLength: Rules.DESCRIPTION_MAX
          placeholderText: ed.t("editor.descriptionPlaceholder")
          font.family: ed.win.fontFamily
          onTextEdited: ed.setDraft("description", text)
          onAccepted: ed.save()
          // Esc sale del campo (el siguiente Esc ya cierra el editor).
          Keys.onEscapePressed: function(event) { ed.forceActiveFocus(); event.accepted = true }
        }
      }

      // ---- guardar
      Item {
        width: parent.width
        height: Math.max(saveRow.height, problemText.implicitHeight) + Style.space(10)

        Text {
          id: problemText
          anchors.left: parent.left
          anchors.right: saveRow.left
          anchors.rightMargin: Style.space(12)
          anchors.verticalCenter: saveRow.verticalCenter
          textFormat: Text.PlainText
          readonly property string why: ed.saveError || ed.problem
          text: why === "duplicate" ? ed.t("editor.duplicate").arg(Rules.arrows(ed.draft.sequence))
            : why ? ed.t("editor.problem." + why) : ""
          color: why === "duplicate" || why === "stale" || why === "file" ? Commons.Color.urgent : ed.win.mutedFg
          font.family: ed.win.fontFamily
          font.pixelSize: Style.font.caption
          wrapMode: Text.WordWrap
        }

        Row {
          id: saveRow
          anchors.right: parent.right
          anchors.bottom: parent.bottom
          spacing: Style.space(8)
          Button { objectName: "cancelButton"; text: ed.t("editor.cancel"); bordered: true; fontFamily: ed.win.fontFamily; onClicked: ed.close() }
          Button {
            objectName: "saveButton"
            text: ed.t("editor.save")
            bordered: true
            foreground: ed.win.accent; background: ed.win.primaryFill
            enabled: ed.problem === ""
            opacity: enabled ? 1 : 0.45
            fontFamily: ed.win.fontFamily
            onClicked: ed.save()
          }
        }
      }
    }
  }
}
