import QtQuick
import QtQuick.Controls.Basic as Controls

// delay, contentItem; tells panelForeground and fontFamily
Controls.ToolTip {
  property color panelForeground: Theme.foreground
  property string fontFamily: Theme.family
  background: Rectangle { radius: Theme.cornerRadius; color: Theme.background; border.width: 1; border.color: Qt.alpha(Theme.foreground, 0.3) }
}
