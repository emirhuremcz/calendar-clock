import QtQuick
import Quickshell
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons
import "app" as App

// A bar with only this widget; what Omarchy's own bar would offer it is played by "stage".
ShellRoot {
  PanelWindow {
    id: strip
    anchors { top: true; left: true; right: true }
    implicitHeight: Style.bar.sizeHorizontal
    color: Commons.Color.background
    QtObject {
      id: stage
      property bool vertical: false
      property string position: "top"
      property int barSize: Style.bar.sizeHorizontal
      property color foreground: Commons.Color.foreground
      property color barForeground: Commons.Color.foreground
      property color background: Commons.Color.background
      property color urgent: Commons.Color.urgent
      property bool foregroundAnimationEnabled: false
      property string fontFamily: Style.font.family
      property var shell: null
      property var activePopout: null
      function requestPopout(popout) { activePopout = popout }
      function releasePopout() { activePopout = null }
      function showTooltip() {}
      function hideTooltip() {}
      function run() {}
      function switchPanelFrom() { return false }
    }
    App.BarWidget { id: widget; anchors.centerIn: parent; height: parent.height; bar: stage }
  }
  IpcHandler { target: "test"; function open(): void { widget.open() } function state(): string { return widget.opened ? "open" : "closed" } }
}
