import QtQuick
import QtQuick.Shapes
import Quickshell
import Quickshell.Wayland
import qs.Commons
import qs.Commons as Commons

// La raya del gesto (ESQUEMA M5.T2.S1, `hudStyle: "trail"`): sigue los eventos `point` del motor
// (posición real del cursor) sobre la pantalla donde empezó. Al soltar: con combinación
// desaparece; sin ella, se pone roja `hudFailMs` y desaparece. Capa sin entrada (mask vacía): nunca
// roba un clic. Las teclas siguen saliendo en Hud.qml; esto solo añade la línea.
PanelWindow {
  id: trail

  property var service: null
  property var pts: []
  property bool failed: false
  property bool shown: false
  property var scr: null

  readonly property int maxPoints: 4000   // un gesto largo de varios segundos, sin crecer sin fin

  function screenAt(x, y) {
    var list = Quickshell.screens
    for (var i = 0; i < list.length; i++) {
      var s = list[i]
      if (x >= s.x && x < s.x + s.width && y >= s.y && y < s.y + s.height) return s
    }
    return list.length > 0 ? list[0] : null
  }

  function handle(ev) {
    if (ev.ev === "point") {
      if (typeof ev.x !== "number" || typeof ev.y !== "number") return
      if (!shown || failed) {
        scr = screenAt(ev.x, ev.y)
        pts = []
        failed = false
        failTimer.stop()
        shown = true
      }
      if (!scr || pts.length >= maxPoints) return
      var next = pts.slice()
      next.push(Qt.point(ev.x - scr.x, ev.y - scr.y))
      pts = next
    } else if (ev.ev === "end") {
      if (ev.matched || !shown) {
        shown = false
      } else {
        failed = true
        failTimer.interval = service ? service.settings.hudFailMs : 700
        failTimer.restart()
      }
    } else if (ev.ev === "click" || ev.ev === "cancel") {
      shown = false
    }
  }

  Timer { id: failTimer; onTriggered: { trail.shown = false; trail.failed = false } }

  Connections {
    target: trail.service
    function onEngineEvent(ev) { trail.handle(ev) }
  }

  screen: scr
  visible: shown && scr !== null
  color: "transparent"
  exclusionMode: ExclusionMode.Ignore
  WlrLayershell.layer: WlrLayer.Overlay
  WlrLayershell.namespace: "super-mouse-gestures-trail"
  WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
  mask: Region {}
  anchors { left: true; top: true; right: true; bottom: true }

  Shape {
    anchors.fill: parent
    preferredRendererType: Shape.CurveRenderer
    ShapePath {
      strokeColor: trail.failed ? Commons.Color.urgent : Commons.Color.accent
      strokeWidth: Style.space(4)
      fillColor: "transparent"
      capStyle: ShapePath.RoundCap
      joinStyle: ShapePath.RoundJoin
      PathPolyline { path: trail.pts }
    }
  }
}
