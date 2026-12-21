import QtQuick
import qs.Commons

// Una opción que se elige con un clic (app de una regla, acción del catálogo, app excluida). Toma
// colores y fuente de la ventana de ajustes (`win`). `hasCursor` = el cursor de teclado está aquí.
Rectangle {
  id: chip

  property var win: null
  property string text: ""
  property bool selected: false
  property bool hasCursor: false
  signal clicked()

  radius: Style.space(3)
  color: selected ? Util.alpha(win.accent, 0.18) : (chipMouse.containsMouse || hasCursor ? win.chipBg : "transparent")
  border.width: hasCursor ? Math.max(2, Style.normalBorderWidth * 2) : Style.normalBorderWidth
  border.color: selected || hasCursor ? win.accent : win.lineColor
  width: chipText.implicitWidth + Style.space(18)
  height: Style.space(28)

  Text {
    id: chipText
    anchors.centerIn: parent
    textFormat: Text.PlainText
    text: chip.text
    color: chip.selected ? chip.win.accent : chip.win.fg
    font.family: chip.win.fontFamily
    font.pixelSize: Style.font.caption
    font.bold: chip.selected
  }

  MouseArea { id: chipMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: chip.clicked() }
}
