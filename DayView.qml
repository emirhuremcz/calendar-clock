import QtQuick
import "kit"
import "Events.js" as Events

// The events of one day, and a way to add another.
Column {
  id: view

  property var texts
  property var events: []
  property var calendars: ({})
  property string dayKey: ""
  property color foreground
  property string fontFamily
  signal picked(var event)

  spacing: Theme.space(4)

  Text {
    visible: view.events.length === 0
    textFormat: Text.PlainText
    text: view.texts.t("noEvents")
    color: Theme.faint(view.foreground, 1.5)
    font.family: view.fontFamily
    font.pixelSize: Theme.body
  }

  Repeater {
    model: view.events

    Rectangle {
      id: row
      required property var modelData
      readonly property var calendar: view.calendars[modelData.calendar] || ({ name: "", color: "transparent" })
      width: view.width
      height: lines.height + Theme.space(14)
      radius: Theme.cornerRadius
      color: rowMouse.containsMouse ? Theme.hoverFill(view.foreground) : "transparent"

      Rectangle {
        id: stripe
        anchors.left: parent.left
        anchors.leftMargin: Theme.space(8)
        anchors.verticalCenter: parent.verticalCenter
        width: Theme.space(3)
        height: lines.height
        radius: width / 2
        color: row.calendar.color
      }

      Column {
        id: lines
        anchors.left: stripe.right
        anchors.right: parent.right
        anchors.margins: Theme.space(10)
        anchors.verticalCenter: parent.verticalCenter
        spacing: Theme.space(2)

        Text {
          width: parent.width
          textFormat: Text.PlainText
          elide: Text.ElideRight
          maximumLineCount: 1
          text: row.modelData.title
          color: view.foreground
          font.family: view.fontFamily
          font.pixelSize: Theme.body
        }
        Text {
          width: parent.width
          textFormat: Text.PlainText
          elide: Text.ElideRight
          maximumLineCount: 1
          text: [Events.timeLabel(row.modelData, view.dayKey, view.texts.t("allDay")), row.calendar.name,
            Events.shortText(row.modelData.location, 80)].filter(function(part) { return part !== "" }).join("  ·  ")
          color: Theme.faint(view.foreground, 1.5)
          font.family: view.fontFamily
          font.pixelSize: Theme.caption
        }
      }

      MouseArea {
        id: rowMouse
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: view.picked(row.modelData)
      }
    }
  }
}
