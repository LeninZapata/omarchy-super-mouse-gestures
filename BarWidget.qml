import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

// Icono en la barra (ESQUEMA M6.T1.S1): muestra si los gestos están encendidos y, con un clic,
// los enciende o apaga. No guarda nada: todo va al servicio (Service.qml).
BarWidget {
  id: root
  moduleName: "leninzapata.super-mouse-gestures"
  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  readonly property var service: bar && bar.shell ? bar.shell.firstPartyServiceFor("leninzapata.super-mouse-gestures") : null
  readonly property bool gesturesOn: service ? service.settings.enabled === true : false

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: "\u{F07CB}"
    opacity: root.gesturesOn ? 1 : 0.45
    tooltipText: root.gesturesOn ? strings.t("bar.tooltipOn") : strings.t("bar.tooltipOff")
    onPressed: function(mouseButton) {
      if (root.service && mouseButton === Qt.LeftButton) root.service.toggleFromBar()
    }
  }
}
