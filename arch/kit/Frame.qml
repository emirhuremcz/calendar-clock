import QtQuick

// The box around a field.
Rectangle {
  property bool focused: false
  property color foreground: Theme.foreground
  radius: Theme.cornerRadius
  color: Qt.alpha(foreground, 0.05)
  border.width: 1
  border.color: focused ? Theme.accent : Qt.alpha(foreground, 0.3)
}
