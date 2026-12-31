//@ pragma UseQApplication
import QtQuick
import Quickshell
import Quickshell.Io

// The time in COSMIC's panel. A click opens the calendar under it. The panel shows this small window as its own part.
ShellRoot {
  id: root

  Component.onCompleted: Quickshell.watchFiles = false  // as in ../shell.qml

  property date now: new Date()
  // COSMIC's own clock settings, so that it reads the same as before.
  readonly property string settings: (Quickshell.env("XDG_CONFIG_HOME") || Quickshell.env("HOME") + "/.config") + "/cosmic/com.system76.CosmicAppletTime/v1/"
  readonly property string time: Qt.formatTime(now, military.text().trim() === "true" ? "HH:mm" : Qt.locale().timeFormat(Locale.ShortFormat).replace(/[:.]ss?/, ""))
  readonly property string anchor: Quickshell.env("COSMIC_PANEL_ANCHOR") || "Top"
  readonly property bool upright: anchor === "Left" || anchor === "Right"

  FileView { id: military; path: root.settings + "military_time"; blockLoading: true; watchChanges: true; printErrors: false; onFileChanged: reload() }

  // Short steps, so it is right again soon after the computer slept.
  Timer {
    running: true
    repeat: true
    interval: 1000
    onTriggered: { var next = new Date(); if (next.getMinutes() !== root.now.getMinutes() || Math.abs(next - root.now) > 60000) root.now = next }
  }
  Process { id: command }

  FloatingWindow {
    title: "Calendar Clock"
    color: "transparent"
    implicitWidth: label.implicitWidth + 16
    implicitHeight: label.implicitHeight + 8
    minimumSize: Qt.size(implicitWidth, implicitHeight)
    maximumSize: minimumSize

    Rectangle {
      anchors.fill: parent
      radius: height / 2
      color: Qt.alpha(label.color, area.containsMouse ? 0.12 : 0)
    }
    Text {
      id: label
      anchors.centerIn: parent
      horizontalAlignment: Text.AlignHCenter
      textFormat: Text.PlainText
      color: Application.styleHints.colorScheme === Qt.ColorScheme.Light ? "#1b1b1b" : "#f0f0f0"
      font.pixelSize: 14
      text: root.upright ? root.time.replace(/[: ]/g, "\n") : root.now.toLocaleDateString(Qt.locale(), "ddd d MMM") + "  " + root.time
    }
    MouseArea {
      id: area
      anchors.fill: parent
      hoverEnabled: true
      onClicked: { command.command = ["calendar-clock", "toggle", root.anchor === "Bottom" ? "bottom" : "top", "center"]; command.startDetached() }
    }
  }
}
