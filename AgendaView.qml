import QtQuick
import "kit"
import "Events.js" as Events

// What is coming up, as a table: the time, the event and its calendar, day by day.
Column {
  id: view

  property var texts
  property var eventsByDay: ({})
  property var calendars: ({})
  property string todayKey: ""
  property int days: 7
  property var dateLocale
  property color foreground
  property string fontFamily
  property date now: new Date()
  signal picked(var event)
  signal joined(string url)
  signal daysChosen(int days)

  // Room for the longest time, "12:58 PM – 12:58 PM" in some regions, and a gap before the title.
  readonly property int timeWidth: Math.max(Theme.space(110), Math.ceil(longest.advanceWidth) + Theme.space(14))
  TextMetrics {
    id: longest
    font.family: view.fontFamily
    font.pixelSize: Theme.bodySmall
    text: Events.showTime("22:58") + " – " + Events.showTime("22:58")
  }

  readonly property color faint: Theme.faint(foreground, 1.5)
  readonly property var rows: todayKey === "" ? [] : Events.agenda(eventsByDay, todayKey, days, Qt.formatTime(now, "HH:mm"))

  spacing: Theme.space(12)

  // What is over turns faint while the table is on screen.
  Timer {
    interval: 30000
    repeat: true
    triggeredOnStart: true
    running: view.visible
    onTriggered: view.now = new Date()
  }

  component Words: Text {
    textFormat: Text.PlainText
    elide: Text.ElideRight
    maximumLineCount: 1
    color: view.foreground
    font.family: view.fontFamily
    font.pixelSize: Theme.body
  }

  function dayLabel(key) {
    var p = key.split("-")
    var date = new Date(Number(p[0]), Number(p[1]) - 1, Number(p[2]), 12).toLocaleDateString(view.dateLocale, view.texts.t("dayFormat"))
    return key === view.todayKey ? view.texts.t("todayDate").arg(date) : key === Events.nextDay(view.todayKey) ? view.texts.t("tomorrowDate").arg(date) : date
  }

  Row {
    width: parent.width
    spacing: Theme.space(6)

    Repeater {
      model: [1, 7, 30]

      Button {
        required property int modelData
        bordered: true
        selected: view.days === modelData
        fontSize: Theme.bodySmall
        foreground: view.foreground
        fontFamily: view.fontFamily
        text: modelData === 1 ? view.texts.t("today") : view.texts.tn("days", modelData).arg(Theme.number(modelData))
        onClicked: view.daysChosen(modelData)
      }
    }
  }

  Words {
    visible: view.rows.length === 0
    text: view.texts.t("noEvents")
    color: view.faint
  }

  Repeater {
    model: view.rows

    Column {
      id: group
      required property var modelData
      width: view.width
      spacing: Theme.space(2)

      Words {
        width: parent.width
        text: view.dayLabel(group.modelData.day)
        color: group.modelData.day === view.todayKey ? view.foreground : view.faint
        font.pixelSize: Theme.bodySmall
        font.bold: true
      }
      Rectangle { width: parent.width; height: 1; color: view.foreground; opacity: 0.15 }

      Repeater {
        model: group.modelData.events

        Rectangle {
          id: row
          required property var modelData
          readonly property var event: modelData.event
          readonly property var calendar: view.calendars[event.calendar] || ({ name: "", color: "transparent" })
          width: group.width
          height: title.implicitHeight + Theme.space(10)
          radius: Theme.cornerRadius
          color: mouse.containsMouse ? Theme.hoverFill(view.foreground) : "transparent"

          Item {
            anchors.fill: parent
            opacity: row.modelData.over ? 0.45 : 1

            Words {
              id: time
              anchors.left: parent.left
              anchors.leftMargin: Theme.space(4)
              anchors.verticalCenter: parent.verticalCenter
              width: view.timeWidth
              text: Events.timeLabel(row.event, group.modelData.day, view.texts.t("allDay"))
              color: view.faint
              font.pixelSize: Theme.bodySmall
            }
            Words {
              id: title
              anchors.left: time.right
              anchors.right: dot.left
              anchors.rightMargin: Theme.space(10) + (joinLink.visible ? joinLink.width + Theme.space(12) : 0)
              anchors.verticalCenter: parent.verticalCenter
              text: [row.event.title, Events.shortText(row.event.location, 80)].filter(function(part) { return part !== "" }).join("  ·  ")
            }
            Rectangle {
              id: dot
              anchors.right: calendarName.left
              anchors.rightMargin: Theme.space(6)
              anchors.verticalCenter: parent.verticalCenter
              width: Theme.space(8)
              height: width
              radius: width / 2
              color: row.calendar.color
            }
            Words {
              id: calendarName
              anchors.right: parent.right
              anchors.rightMargin: Theme.space(4)
              anchors.verticalCenter: parent.verticalCenter
              width: Theme.space(130)
              text: row.calendar.name
              color: view.faint
              font.pixelSize: Theme.bodySmall
            }
          }

          MouseArea {
            id: mouse
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: view.picked(row.event)
          }
          JoinLink {
            id: joinLink
            x: dot.x - width - Theme.space(12)
            anchors.verticalCenter: parent.verticalCenter
            texts: view.texts
            url: row.event.join || ""
            font.family: view.fontFamily
            onJoined: function(url) { view.joined(url) }
          }
        }
      }
    }
  }
}
