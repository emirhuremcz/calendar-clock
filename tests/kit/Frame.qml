import QtQuick

Rectangle {
  property bool focused: false
  property color foreground
  radius: 6
  color: Qt.alpha(foreground, 0.05)
  border.width: 1
  border.color: Qt.alpha(foreground, focused ? 0.8 : 0.4)
}
