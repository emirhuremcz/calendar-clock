import QtQuick
import "kit"

// "Join" on an event that has an online meeting.
Text {
  id: link
  property var texts
  property string url: ""
  signal joined(string url)

  visible: url !== ""
  width: visible ? implicitWidth : 0
  textFormat: Text.PlainText
  text: texts ? texts.t("join") : ""
  color: Theme.accent
  font.pixelSize: Theme.bodySmall
  font.bold: true
  font.underline: mouse.containsMouse

  MouseArea {
    id: mouse
    anchors.fill: parent
    anchors.margins: -Theme.space(5)
    hoverEnabled: true
    cursorShape: Qt.PointingHandCursor
    onClicked: link.joined(link.url)
  }
}
