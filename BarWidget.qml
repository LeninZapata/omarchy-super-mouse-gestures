import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

// Icono en la barra (ESQUEMA M6.T1): muestra si los gestos están encendidos. Clic izquierdo =
// encender/apagar; clic derecho = menú (M6.T1.S2): encender/apagar, qué se ve al dibujar, tamaño
// de las teclas, editar gestures.json y abrir el log. No guarda nada: todo va al servicio.
BarWidget {
  id: root
  moduleName: "leninzapata.super-mouse-gestures"
  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  readonly property var service: bar && bar.shell ? bar.shell.firstPartyServiceFor("leninzapata.super-mouse-gestures") : null
  readonly property bool gesturesOn: service ? service.settings.enabled === true : false
  readonly property bool gesturesPaused: service ? service.paused === true : false
  property bool popupOpen: false
  function close() { popupOpen = false }

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: "\u{F07CB}"
    // En pausa (E1) se ve como apagado, y el texto dice por qué y que vuelven solos.
    opacity: root.gesturesOn && !root.gesturesPaused ? 1 : 0.45
    tooltipText: root.gesturesPaused ? strings.t("bar.tooltipPaused") : root.gesturesOn ? strings.t("bar.tooltipOn") : strings.t("bar.tooltipOff")
    onPressed: function(mouseButton) {
      if (!root.service) return
      if (mouseButton === Qt.RightButton) root.popupOpen = !root.popupOpen
      else root.service.toggleFromBar()
    }
  }

  PopupCard {
    id: popup
    anchorItem: root
    bar: root.bar
    owner: root
    open: root.popupOpen
    contentWidth: popup.fittedContentWidth(Style.space(300))
    contentHeight: popup.fittedContentHeight(column.implicitHeight)

    Column {
      id: column
      width: parent.width
      spacing: Style.space(6)

      PopupMenuRow {
        text: strings.t("menu.enabled")
        checked: root.gesturesOn
        onTriggered: if (root.service) root.service.toggleFromBar()
      }

      PanelSeparator { width: parent.width }

      Text {
        textFormat: Text.PlainText
        text: strings.t("menu.show")
        color: Commons.Color.popups.text
        opacity: 0.7
        font.family: Style.font.family
        font.pixelSize: Style.font.body
      }

      ButtonGroup {
        width: parent.width
        options: [
          { value: "none", label: strings.t("hud.none") },
          { value: "keys", label: strings.t("hud.keys") },
          { value: "trail", label: strings.t("hud.trail") },
          { value: "both", label: strings.t("hud.both") }
        ]
        value: root.service ? root.service.settings.hudStyle : "keys"
        onChanged: function(v) { if (root.service) root.service.setSetting("hudStyle", v) }
      }

      NumberField {
        width: parent.width
        label: strings.t("menu.keySize")
        from: 50
        to: 200
        stepSize: 10
        value: root.service ? root.service.settings.hudScale : 100
        onModified: function(v) { if (root.service) root.service.setSetting("hudScale", v) }
      }

      PanelSeparator { width: parent.width }

      PopupMenuRow {
        text: strings.t("menu.settings")
        onTriggered: { root.close(); if (root.service) root.service.openSettings() }
      }

      PopupMenuRow {
        text: strings.t("menu.editGestures")
        onTriggered: { root.close(); if (root.service) root.service.openGestures() }
      }

      PopupMenuRow {
        text: strings.t("menu.openLog")
        onTriggered: { root.close(); if (root.service) root.service.openLog() }
      }
    }
  }
}
