import QtQuick
import Quickshell
import Quickshell.Wayland
import qs.Commons
import qs.Commons as Commons

// Las teclas del gesto en pantalla (ESQUEMA M5.T1, estilo `keys`): una tecla por trazo, una
// junto a otra, junto al punto donde empezó el gesto. Al soltar: con combinación desaparece;
// sin ella, borde rojo `hudFailMs` y desaparece. Es una capa sin entrada (mask vacía): nunca
// roba un clic. Lo alimenta Service.qml con cada evento del motor.
PanelWindow {
  id: hud

  property var service: null
  property string seq: ""
  property string actionText: ""
  property bool failed: false
  property bool shown: false
  property int px: 0
  property int py: 0

  readonly property var arrows: ({ "U": "↑", "D": "↓", "L": "←", "R": "→", "9": "↗", "7": "↖", "3": "↘", "1": "↙" })
  readonly property int gap: Style.space(18)          // separación del cursor
  readonly property real k: service ? service.settings.hudScale / 100 : 1   // hudScale (B5)
  // hudStyle (Settings.js): las teclas salen con "keys" y "both".
  readonly property bool wanted: !service || service.settings.hudStyle === "keys" || service.settings.hudStyle === "both"

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  function screenAt(x, y) {
    var list = Quickshell.screens
    for (var i = 0; i < list.length; i++) {
      var s = list[i]
      if (x >= s.x && x < s.x + s.width && y >= s.y && y < s.y + s.height) return s
    }
    return list.length > 0 ? list[0] : null
  }

  function labelFor(ev) {
    // D4: la descripción de la regla (su `label`) gana al nombre del builtin. En un builtin el motor
    // solo manda `label` si la regla trae uno propio.
    if (ev.label) return String(ev.label).slice(0, 80)
    return ev.match ? strings.t("action." + ev.match) : ""
  }

  function handle(ev) {
    if (ev.ev === "seq") {
      if (!shown) {
        // Sin posición (Hyprland no respondió): centro de la primera pantalla.
        var sc = screenAt(ev.x || 0, ev.y || 0)
        px = ev.x !== null && ev.x !== undefined ? ev.x : (sc ? sc.x + sc.width / 2 : 0)
        py = ev.y !== null && ev.y !== undefined ? ev.y : (sc ? sc.y + sc.height / 2 : 0)
        failed = false
        failTimer.stop()
        shown = true
      }
      seq = String(ev.seq || "")
      actionText = labelFor(ev)
    } else if (ev.ev === "end") {
      if (ev.matched || !ev.seq) {
        shown = false
      } else {
        seq = String(ev.seq)
        actionText = ""
        failed = true
        shown = true
        failTimer.interval = service ? service.settings.hudFailMs : 700
        failTimer.restart()
      }
    } else if (ev.ev === "click" || ev.ev === "cancel" || ev.ev === "recorded") {
      shown = false
    }
  }

  Timer { id: failTimer; onTriggered: hud.shown = false }

  Connections {
    target: hud.service
    function onEngineEvent(ev) { hud.handle(ev) }
  }

  // La pantalla va en una propiedad propia (como en Trail.qml): leer `screen` dentro de `visible`
  // daba «Binding loop detected for property visible» al cambiar de monitor.
  readonly property var target: screenAt(px, py)
  screen: target
  visible: shown && wanted && target !== null
  color: "transparent"
  exclusionMode: ExclusionMode.Ignore
  WlrLayershell.layer: WlrLayer.Overlay
  WlrLayershell.namespace: "super-mouse-gestures"
  WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
  mask: Region {}

  anchors { left: true; top: true }
  // Abajo a la derecha del punto de inicio, sin salirse de la pantalla.
  margins {
    left: target ? Math.max(0, Math.min(px - target.x + gap, target.width - implicitWidth)) : 0
    top: target ? Math.max(0, Math.min(py - target.y + gap, target.height - implicitHeight)) : 0
  }
  implicitWidth: box.implicitWidth
  implicitHeight: box.implicitHeight

  Rectangle {
    id: box
    implicitWidth: row.implicitWidth + Style.space(16)
    implicitHeight: row.implicitHeight + Style.space(12)
    radius: Style.space(10)
    color: Commons.Color.popups.background
    border.width: 2
    border.color: hud.failed ? Commons.Color.urgent : Commons.Color.popups.border

    Row {
      id: row
      anchors.centerIn: parent
      spacing: Style.space(6)

      Repeater {
        model: hud.seq.split("")
        delegate: Rectangle {
          required property string modelData
          width: Math.round(Style.space(34) * hud.k)
          height: Math.round(Style.space(34) * hud.k)
          radius: Math.round(Style.space(6) * hud.k)
          color: "transparent"
          border.width: 2
          border.color: hud.failed ? Commons.Color.urgent : Commons.Color.popups.text
          Text {
            anchors.centerIn: parent
            textFormat: Text.PlainText
            text: hud.arrows[parent.modelData] || "?"
            color: hud.failed ? Commons.Color.urgent : Commons.Color.popups.text
            font.family: Style.font.family
            font.pixelSize: Math.round(Style.space(20) * hud.k)
            font.bold: true
          }
        }
      }

      Text {
        visible: hud.actionText.length > 0
        anchors.verticalCenter: parent.verticalCenter
        leftPadding: Style.space(4)
        textFormat: Text.PlainText
        text: hud.actionText
        color: Commons.Color.popups.text
        font.family: Style.font.family
        font.pixelSize: Math.round(Style.font.body * hud.k)
      }
    }
  }
}
