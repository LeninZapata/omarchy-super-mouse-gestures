import QtQuick
import Quickshell
import qs.Commons
import qs.Commons as Commons
import qs.Ui
import "Settings.js" as Settings

// Ventana de ajustes (M7.T1), con la piel de super-workspace-lock: pestañas, tarjetas de ajuste
// y pie de teclas. No guarda nada por sí misma: cada cambio va al servicio (setSetting /
// saveEnabled), que normaliza, escribe settings.json y relanza el motor si hace falta.
// Sin campos de texto (decisión de la C): los números van con −/+.
FloatingWindow {
  id: win

  property var service: null
  property var strings: null

  // ------------------------------------------------------------------ tema
  readonly property color bg: Color.menu.background
  readonly property color fg: Color.menu.text
  readonly property color accent: Color.accent
  readonly property color mutedFg: Util.alpha(fg, 0.55)
  readonly property color lineColor: Util.alpha(fg, 0.14)
  readonly property color chipBg: Util.alpha(fg, 0.07)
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
    ? ["enabled", "hudStyle", "hudScale", "hudFailMs", "moveThreshold", "segmentMin", "maxSegments"].filter(function(r) {
        return (r !== "hudScale" || Settings.showsKeys(settings.hudStyle)) && (r !== "hudFailMs" || settings.hudStyle !== "none")
      })
    : ["editJson", "openLog"]
  readonly property string currentRow: focusArea === "options" ? (rows[Math.min(optCursor, rows.length - 1)] || "") : ""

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

  function deviceText() {
    var d = settings.devices
    if (!d || d.length === 0) return t("card.enabled.noDevice")
    return t("card.enabled.desc").arg(d.map(function(x) { return x.name }).join(", "))
  }

  // ←/→ sobre la tarjeta actual: lo mismo que los botones.
  function changeRow(dir) {
    var r = currentRow
    if (r === "enabled") { if (service && service.settingsLoaded) service.saveEnabled(dir > 0) }
    else if (r === "hudStyle") set("hudStyle", cycle(Settings.HUD_STYLES, settings.hudStyle, dir))
    else if (r !== "" && Settings.EDITABLE.indexOf(r) >= 0) stepKey(r, dir)
  }

  // Enter: lo que abre algo.
  function activateRow() {
    if (!service) return
    if (currentRow === "editJson") service.openGestures()
    else if (currentRow === "openLog") service.openLog()
  }

  function enterOptions() { focusArea = "options"; optCursor = 0 }
  function backToList() { focusArea = "list"; keys.forceActiveFocus() }

  onTabChanged: { focusArea = "list"; optCursor = 0 }
  onVisibleChanged: {
    if (!visible) return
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
      var up = event.key === Qt.Key_Up, down = event.key === Qt.Key_Down
      var left = event.key === Qt.Key_Left, right = event.key === Qt.Key_Right
      var enter = event.key === Qt.Key_Return || event.key === Qt.Key_Enter
      if (win.focusArea === "options") {
        // nivel opciones: ↑/↓ tarjeta · ←/→ valor · enter abrir · esc volver
        if (event.key === Qt.Key_Escape) win.backToList()
        else if (up || down) win.optCursor = Math.max(0, Math.min(win.rows.length - 1, win.optCursor + (up ? -1 : 1)))
        else if (left || right) win.changeRow(left ? -1 : 1)
        else if (enter) win.activateRow()
        else return
      } else {
        // nivel pestañas: ←/→ pestaña · enter o ↓ opciones · esc cerrar
        if (event.key === Qt.Key_Escape) win.service.closeSettings()
        else if (left || right) win.tab = win.tab === "gestures" ? "general" : "gestures"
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
            model: [{ id: "gestures", icon: "\u{F07CB}", label: "tab.gestures" }, { id: "general", icon: "󰒓", label: "tab.general" }]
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
        Flickable {
          anchors.fill: parent
          visible: win.tab === "gestures"
          contentHeight: gesturesCol.implicitHeight
          clip: true
          boundsBehavior: Flickable.StopAtBounds

          Column {
            id: gesturesCol
            width: parent.width
            spacing: Style.space(8)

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
              description: win.deviceText()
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
          model: win.focusArea === "options"
            ? (win.tab === "gestures"
                ? [{ keys: "↑/↓", hint: "hint.move" }, { keys: "enter", hint: "hint.open" }, { keys: "esc", hint: "hint.back" }]
                : [{ keys: "↑/↓", hint: "hint.move" }, { keys: "←/→", hint: "hint.change" }, { keys: "esc", hint: "hint.back" }])
            : [{ keys: "enter", hint: "hint.options" }, { keys: "←/→", hint: "hint.switchTab" }, { keys: "esc", hint: "hint.close" }]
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
