import QtQuick
import "kit"
import "Model.js" as Model

// A small month to pick a day from, under a date field.
Column {
  id: help

  property string value: ""        // yyyy-mm-dd
  property string todayKey: Model.keyForDate(new Date())
  property int weekStart: 1
  property var dateLocale: Qt.locale()
  property color foreground
  property string fontFamily
  signal picked(string day)

  property int year: 2000
  property int month: 0
  function follow() {
    var parts = (value !== "" ? value : todayKey).split("-")
    year = Number(parts[0])
    month = Number(parts[1]) - 1
  }
  function step(by) { var next = Model.stepMonth(year, month, by); year = next.year; month = next.month }
  onValueChanged: follow()
  Component.onCompleted: follow()

  readonly property int cell: Theme.space(30)
  width: cell * 7
  spacing: Theme.space(4)

  component Words: Text {
    textFormat: Text.PlainText
    horizontalAlignment: Text.AlignHCenter
    verticalAlignment: Text.AlignVCenter
    color: help.foreground
    font.family: help.fontFamily
    font.pixelSize: Theme.bodySmall
  }

  Item {
    width: parent.width
    height: Theme.space(28)
    Button { anchors.left: parent.left; text: "‹"; foreground: help.foreground; fontFamily: help.fontFamily; onClicked: help.step(-1) }
    Words {
      anchors.centerIn: parent
      text: help.dateLocale.standaloneMonthName(help.month, Locale.LongFormat) + " " + help.year
      font.capitalization: Font.Capitalize
      font.bold: true
    }
    Button { anchors.right: parent.right; text: "›"; foreground: help.foreground; fontFamily: help.fontFamily; onClicked: help.step(1) }
  }

  Row {
    Repeater {
      model: Model.weekdayOrder(help.weekStart)
      Words {
        required property int modelData
        width: help.cell
        height: Theme.space(18)
        text: help.dateLocale.standaloneDayName(modelData, Locale.NarrowFormat)
        color: Theme.faint(help.foreground, 1.6)
        font.pixelSize: Theme.caption
      }
    }
  }

  Column {
    Repeater {
      model: Model.monthGrid(help.year, help.month, help.weekStart, help.todayKey)
      Row {
        required property var modelData
        Repeater {
          model: modelData.days
          Rectangle {
            id: day
            required property var modelData
            readonly property bool chosen: modelData.key === help.value
            width: help.cell
            height: Theme.space(26)
            radius: Theme.cornerRadius
            color: chosen ? Theme.selectionFill(help.foreground) : mouse.containsMouse ? Theme.hoverFill(help.foreground) : "transparent"
            border.width: modelData.today ? 1 : 0
            border.color: Theme.accent
            Words {
              anchors.fill: parent
              text: Theme.number(day.modelData.day)
              color: day.modelData.inMonth ? help.foreground : Theme.faint(help.foreground, 2.2)
              font.bold: day.chosen
            }
            MouseArea { id: mouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: help.picked(day.modelData.key) }
          }
        }
      }
    }
  }
  WheelHandler { property real turned: 0; onWheel: function(wheel) { turned += wheel.angleDelta.y; if (Math.abs(turned) >= 120) { help.step(turned > 0 ? -1 : 1); turned = 0 } } }
}
