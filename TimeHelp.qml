import QtQuick
import "kit"

// The times of a day to pick from, under a time field.
ListView {
  id: help

  property string value: ""        // HH:MM
  property var choices: []         // [{time, label, note}]
  property color foreground
  property string fontFamily
  signal picked(string time)

  function follow() {
    var best = 0
    for (var i = 0; i < choices.length; i++) if (choices[i].time <= value) best = i
    positionViewAtIndex(best, ListView.Center)
  }
  onVisibleChanged: if (visible) Qt.callLater(follow)

  implicitWidth: Theme.space(150)
  implicitHeight: Math.min(choices.length * Theme.space(26), Theme.space(208))
  clip: true
  boundsBehavior: Flickable.StopAtBounds
  model: choices

  delegate: Rectangle {
    id: row
    required property var modelData
    readonly property bool chosen: modelData.time === help.value
    width: ListView.view.width
    height: Theme.space(26)
    radius: Theme.cornerRadius
    color: chosen ? Theme.selectionFill(help.foreground) : mouse.containsMouse ? Theme.hoverFill(help.foreground) : "transparent"

    Text {
      anchors.left: parent.left
      anchors.leftMargin: Theme.space(10)
      anchors.verticalCenter: parent.verticalCenter
      textFormat: Text.PlainText
      text: row.modelData.label
      color: help.foreground
      font.family: help.fontFamily
      font.pixelSize: Theme.body
      font.bold: row.chosen
    }
    Text {
      anchors.right: parent.right
      anchors.rightMargin: Theme.space(10)
      anchors.verticalCenter: parent.verticalCenter
      textFormat: Text.PlainText
      text: row.modelData.note
      color: Theme.faint(help.foreground, 1.5)
      font.family: help.fontFamily
      font.pixelSize: Theme.caption
    }
    MouseArea { id: mouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: help.picked(row.modelData.time) }
  }
}
