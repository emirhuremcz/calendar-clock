import QtQuick
import QtQuick.Controls.Basic as Controls

Controls.TextField {
  property color foreground
  property bool password: false
  echoMode: password ? TextInput.Password : TextInput.Normal
  color: foreground
  placeholderTextColor: Qt.alpha(foreground, 0.5)
  implicitHeight: 30
  background: Rectangle { radius: 6; color: Qt.alpha(foreground, 0.05); border.width: 1; border.color: Qt.alpha(foreground, 0.4) }
}
