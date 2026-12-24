import QtQuick

Rectangle {
  id: root
  property string icon
  property string tip
  property color foreground: Theme.foreground
  signal clicked()
  width: Theme.space(30)
  height: width
  radius: Theme.cornerRadius
  color: mouse.containsMouse ? Theme.hoverFill(foreground) : "transparent"
  Icon { anchors.centerIn: parent; name: root.icon; ink: root.foreground }
  MouseArea { id: mouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: root.clicked() }
  ToolTip {
    id: hint
    visible: mouse.containsMouse && root.tip !== ""
    delay: 500
    contentItem: Text { textFormat: Text.PlainText; text: root.tip; color: hint.panelForeground; font.family: hint.fontFamily; font.pixelSize: Theme.caption }
  }
}
