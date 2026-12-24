import QtQuick
import "kit"
import "Events.js" as Events

// What is on that day. Titles and descriptions come from outside, so
// every Text here is plain text.
ToolTip {
  id: tip

  property var events: []
  property var calendars: ({})
  property var texts: null
  property string dayKey: ""
  readonly property int limit: 6

  delay: 250

  contentItem: Column {
    padding: Theme.space(10)
    spacing: Theme.space(10)

    Repeater {
      model: tip.visible ? tip.events.slice(0, tip.limit) : []

      Row {
        id: entry
        required property var modelData
        readonly property var calendar: tip.calendars[modelData.calendar] || ({ name: "", color: "transparent" })
        spacing: Theme.space(8)

        Rectangle {
          width: Theme.space(3)
          height: details.height
          radius: width / 2
          color: entry.calendar.color
        }

        Column {
          id: details
          width: Theme.space(280)
          spacing: Theme.space(2)

          component Line: Text {
            width: details.width
            visible: text !== ""
            textFormat: Text.PlainText
            wrapMode: Text.Wrap
            elide: Text.ElideRight
            maximumLineCount: 2
            color: Theme.faint(tip.panelForeground, 1.4)
            font.family: tip.fontFamily
            font.pixelSize: Theme.caption
          }

          Line {
            text: entry.modelData.title
            color: tip.panelForeground
            font.pixelSize: Theme.bodySmall
            font.bold: true
          }
          Line {
            text: Events.timeLabel(entry.modelData, tip.dayKey, (tip.texts ? tip.texts.t("allDay") : "")) + "  ·  " + entry.calendar.name
          }
          Line { text: Events.shortText(entry.modelData.location, 120) }
          Line {
            text: Events.shortText(entry.modelData.description, 200)
            maximumLineCount: 3
          }
        }
      }
    }

    Text {
      visible: tip.events.length > tip.limit
      textFormat: Text.PlainText
      text: tip.texts ? tip.texts.tn("more", tip.events.length - tip.limit)
        .arg(Theme.number(tip.events.length - tip.limit)) : ""
      color: Theme.faint(tip.panelForeground, 1.4)
      font.family: tip.fontFamily
      font.pixelSize: Theme.caption
    }
  }
}
