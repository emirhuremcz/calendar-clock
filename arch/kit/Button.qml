import QtQuick

// text, selected, bordered, enabled, fontSize, foreground, fontFamily; clicked()
Rectangle {
  id: root
  property string text
  property bool selected: false
  property bool bordered: false
  property real fontSize: Theme.body
  property color foreground: Theme.foreground
  property string fontFamily: Theme.family
  signal clicked()

  implicitWidth: label.implicitWidth + Theme.space(20)
  implicitHeight: label.implicitHeight + Theme.space(12)
  opacity: enabled ? 1 : 0.5
  radius: Theme.cornerRadius
  color: selected ? Qt.alpha(Theme.accent, 0.3) : mouse.containsMouse ? Theme.hoverFill(foreground) : "transparent"
  border.width: bordered ? 1 : 0
  border.color: selected ? Theme.accent : Qt.alpha(foreground, 0.35)

  Text {
    id: label
    anchors.centerIn: parent
    textFormat: Text.PlainText
    text: root.text
    color: root.foreground
    font.family: root.fontFamily
    font.pixelSize: root.fontSize
    font.bold: root.selected
  }
  MouseArea { id: mouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: root.clicked() }
}
