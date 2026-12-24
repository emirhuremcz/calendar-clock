import QtQuick

Rectangle {
  id: root
  property string text
  property bool selected: false
  property bool bordered: false
  property real fontSize: 12
  property color foreground
  property string fontFamily
  signal clicked()
  implicitWidth: label.implicitWidth + 20
  implicitHeight: label.implicitHeight + 12
  opacity: enabled ? 1 : 0.5
  radius: 6
  color: selected ? Qt.alpha(foreground, 0.25) : "transparent"
  border.width: bordered ? 1 : 0
  border.color: Qt.alpha(foreground, 0.4)
  Text { id: label; anchors.centerIn: parent; textFormat: Text.PlainText; text: root.text; color: root.foreground; font.family: root.fontFamily; font.pixelSize: root.fontSize; font.bold: root.selected }
  MouseArea { anchors.fill: parent; onClicked: root.clicked() }
}
