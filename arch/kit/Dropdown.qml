import QtQuick
import QtQuick.Controls.Basic as Controls

// options [{value, label}], value, showLabel, foreground, fontFamily; changed(value)
Item {
  id: root
  property string value
  property var options: []
  property bool showLabel: false
  property color foreground: Theme.foreground
  property string fontFamily: Theme.family
  signal changed(string value)
  onVisibleChanged: if (!visible) list.close()

  implicitWidth: Theme.space(200)
  implicitHeight: Theme.controlHeight
  opacity: enabled ? 1 : 0.5
  readonly property int current: options.findIndex(function(option) { return option.value === value })

  component Words: Text {
    anchors.fill: parent
    anchors.leftMargin: Theme.space(10)
    anchors.rightMargin: Theme.space(10)
    verticalAlignment: Text.AlignVCenter
    textFormat: Text.PlainText
    elide: Text.ElideRight
    color: root.foreground
    font.family: root.fontFamily
    font.pixelSize: Theme.body
  }

  Frame {
    anchors.fill: parent
    focused: list.opened
    foreground: root.foreground
    Words { text: root.current < 0 ? "" : root.options[root.current].label; anchors.rightMargin: Theme.space(26) }
    Icon { name: "down"; ink: Qt.alpha(root.foreground, 0.7); size: Theme.space(12); anchors.right: parent.right; anchors.rightMargin: Theme.space(9); anchors.verticalCenter: parent.verticalCenter }
  }
  MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: list.opened ? list.close() : list.open() }

  Controls.Popup {
    id: list
    y: root.height + Theme.space(4)
    width: root.width
    height: Math.min(rows.contentHeight, Theme.space(260)) + 2 * padding
    padding: Theme.space(4)
    background: Rectangle { radius: Theme.cornerRadius; color: Theme.background; border.width: 1; border.color: Qt.alpha(Theme.foreground, 0.3) }
    contentItem: ListView {
      id: rows
      clip: true
      model: root.options
      delegate: Rectangle {
        id: row
        required property var modelData
        width: ListView.view.width
        height: Theme.controlHeight
        radius: Theme.cornerRadius
        color: over.containsMouse ? Theme.hoverFill(root.foreground) : modelData.value === root.value ? Qt.alpha(Theme.accent, 0.25) : "transparent"
        Words { text: row.modelData.label }
        MouseArea { id: over; anchors.fill: parent; hoverEnabled: true; onClicked: { list.close(); root.changed(row.modelData.value) } }
      }
    }
  }
}
