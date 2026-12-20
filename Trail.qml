import QtQuick
import QtQuick.Shapes
import Quickshell
import Quickshell.Wayland
import qs.Commons
import qs.Commons as Commons

// La raya del gesto (ESQUEMA M5.T2.S1, `hudStyle: "trail"`): sigue los eventos `point` del motor
// (posición real del cursor) sobre la pantalla donde empezó. Al soltar: con combinación
// desaparece; sin ella, se pone roja `hudFailMs` y desaparece. Capa sin entrada (mask vacía): nunca
// roba un clic. Las teclas salen aparte (Hud.qml); con `hudStyle: "both"` se ven las dos.
// En la punta, una flecha apunta al eje del último tramo (→ ↑ ← ↓), como pidió Lenin: cambia de
// dirección en cuanto el trazo gira, antes incluso de que el motor sume la letra.
PanelWindow {
  id: trail

  property var service: null
  property var pts: []
  property bool failed: false
  property bool shown: false
  property var scr: null

  readonly property int maxPoints: 4000   // un gesto largo de varios segundos, sin crecer sin fin
  readonly property real tipLookback: Style.space(18)   // tramo que decide hacia dónde mira la flecha
  property real tipAngle: 0          // grados, 0 = derecha, 90 = abajo (y de pantalla hacia abajo)
  property bool tipKnown: false
  readonly property bool diagonals: service ? service.settings.diagonals === true : false
  readonly property color lineColor: failed ? Commons.Color.urgent : Commons.Color.accent

  // El eje (no el ángulo exacto) del último tramo de al menos `tipLookback` px: así la flecha
  // dice lo mismo que las teclas y no tiembla con el pulso. Con diagonales, también a 45° si el
  // tramo está a ±15° de una diagonal (la misma regla que engine/recognizer.py).
  function updateTip(list) {
    var tip = list[list.length - 1]
    for (var i = list.length - 2; i >= 0; i--) {
      var dx = tip.x - list[i].x, dy = tip.y - list[i].y
      if (Math.abs(dx) + Math.abs(dy) < tipLookback) continue
      var big = Math.max(Math.abs(dx), Math.abs(dy)), small = Math.min(Math.abs(dx), Math.abs(dy))
      if (diagonals && small >= big * 0.5774)   // tan(30°)
        tipAngle = dx >= 0 ? (dy >= 0 ? 45 : -45) : (dy >= 0 ? 135 : -135)
      else
        tipAngle = Math.abs(dx) >= Math.abs(dy) ? (dx >= 0 ? 0 : 180) : (dy >= 0 ? 90 : -90)
      tipKnown = true
      return
    }
  }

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
        tipKnown = false
        failed = false
        failTimer.stop()
        shown = true
      }
      if (!scr || pts.length >= maxPoints) return
      var next = pts.slice()
      next.push(Qt.point(ev.x - scr.x, ev.y - scr.y))
      pts = next
      updateTip(next)
    } else if (ev.ev === "end") {
      if (ev.matched || !shown) {
        shown = false
      } else {
        failed = true
        failTimer.interval = service ? service.settings.hudFailMs : 700
        failTimer.restart()
      }
    } else if (ev.ev === "click" || ev.ev === "cancel" || ev.ev === "recorded") {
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
      strokeColor: trail.lineColor
      strokeWidth: Style.space(4)
      fillColor: "transparent"
      capStyle: ShapePath.RoundCap
      joinStyle: ShapePath.RoundJoin
      PathPolyline { path: trail.pts }
    }
  }

  // La flecha: un triángulo con la punta delante del final de la raya, girado sobre ese punto.
  Item {
    visible: trail.tipKnown && trail.pts.length > 1
    x: trail.pts.length ? trail.pts[trail.pts.length - 1].x : 0
    y: trail.pts.length ? trail.pts[trail.pts.length - 1].y : 0
    transform: Rotation { origin.x: 0; origin.y: 0; angle: trail.tipAngle }

    Shape {
      preferredRendererType: Shape.CurveRenderer
      ShapePath {
        strokeColor: trail.lineColor
        strokeWidth: Style.space(2)
        fillColor: trail.lineColor
        joinStyle: ShapePath.RoundJoin
        PathPolyline {
          path: [Qt.point(-Style.space(6), -Style.space(10)), Qt.point(Style.space(12), 0),
                 Qt.point(-Style.space(6), Style.space(10)), Qt.point(-Style.space(6), -Style.space(10))]
        }
      }
    }
  }
}
