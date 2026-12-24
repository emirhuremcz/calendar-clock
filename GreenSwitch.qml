import QtQuick
import "kit"

// The kit's switch, but green when on and gray when off in every theme.
Item {
  id: root

  property bool checked: false
  property bool interactive: true
  property color foreground
  signal toggled()

  readonly property int inset: Theme.space(3)

  implicitWidth: track.width + Theme.space(12)
  implicitHeight: track.height + Theme.space(12)

  Rectangle {
    id: track
    anchors.centerIn: parent
    height: Math.max(22, Math.round(Theme.controlHeight * 0.55))
    width: Math.round(height * 1.9)
    radius: Theme.cornerRadius > 0 ? height / 2 : 0
    color: root.checked ? "#34c759" : "#7d7d82"
    border.width: mouse.containsMouse ? 1 : 0
    border.color: root.foreground

    Behavior on color { ColorAnimation { duration: Theme.duration(120) } }

    Rectangle {
      width: track.height - root.inset * 2
      height: width
      radius: track.radius > 0 ? height / 2 : 0
      x: root.checked !== root.LayoutMirroring.enabled ? track.width - width - root.inset : root.inset
      y: root.inset
      color: "#ffffff"

      Behavior on x { NumberAnimation { duration: Theme.duration(120); easing.type: Easing.OutCubic } }
    }
  }

  MouseArea {
    id: mouse
    anchors.fill: parent
    enabled: root.interactive
    hoverEnabled: true
    cursorShape: Qt.PointingHandCursor
    onClicked: root.toggled()
  }
}
