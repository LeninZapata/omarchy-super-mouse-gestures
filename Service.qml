import QtQuick
import Quickshell
import qs.Commons as Commons

// Servicio del plugin: vive mientras el shell corre (keepLoaded). Será el dueño del
// proceso del motor (engine/main.py) y de settings.json (DATOS.md); en este corte (AN1)
// solo existe y responde por IPC.
Item {
  id: root

  // Los inyecta el shell si existen.
  property var shell: null
  property var manifest: null

  readonly property string pluginId: "leninzapata.super-mouse-gestures"

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  // IPC: omarchy-shell leninzapata.super-mouse-gestures <fn>
  // Es también la puerta de las autopruebas (PLAN.md §1 Accesos).
  Commons.ShellIpc {
    target: root.pluginId

    function state(): string {
      return JSON.stringify({
        version: root.manifest && root.manifest.version ? root.manifest.version : "",
        language: Commons.I18n.language,
        name: strings.t("plugin.name")
      })
    }
  }
}
