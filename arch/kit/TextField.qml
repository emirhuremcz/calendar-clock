import QtQuick
import QtQuick.Controls.Basic as Controls

// A Controls TextField with foreground and password.
Controls.TextField {
  id: root
  property color foreground: Theme.foreground
  property bool password: false

  implicitHeight: Theme.controlHeight
  leftPadding: Theme.space(10)
  rightPadding: Theme.space(10)
  verticalAlignment: TextInput.AlignVCenter
  echoMode: password ? TextInput.Password : TextInput.Normal
  color: foreground
  placeholderTextColor: Qt.alpha(foreground, 0.5)
  selectionColor: Theme.selectionFill(foreground)
  selectedTextColor: foreground
  font.family: Theme.family
  font.pixelSize: Theme.body
  background: Frame { focused: root.activeFocus; foreground: root.foreground }
}
