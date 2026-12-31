import QtQuick
import "kit"

// The events of the day that was picked, under the month. What does not fit scrolls.
Column {
  id: list

  property var texts
  property var events: []
  property var calendars: ({})
  property string dayKey: ""
  property var dateLocale
  property color foreground
  property string fontFamily
  property real room: Infinity  // how high all of this may be; the list gives way
  default property alias tools: corner.data  // the button that adds an event, in the desktop's own look
  signal picked(var event)
  signal joined(string url)

  visible: dayKey !== ""
  spacing: Theme.space(6)
  onDayKeyChanged: scroll.contentY = 0

  Rectangle { width: parent.width; height: 1; color: Qt.alpha(list.foreground, 0.15) }

  Item {
    id: head
    width: parent.width
    height: Math.max(Theme.space(30), corner.height)

    Text {
      anchors.left: parent.left
      anchors.leftMargin: Theme.space(8)
      anchors.right: corner.left
      anchors.verticalCenter: parent.verticalCenter
      textFormat: Text.PlainText
      elide: Text.ElideRight
      text: {
        var p = list.dayKey.split("-")
        return p.length < 3 ? "" : new Date(Number(p[0]), Number(p[1]) - 1, Number(p[2]), 12).toLocaleDateString(list.dateLocale, list.texts.t("dayFormat"))
      }
      color: list.foreground
      font.family: list.fontFamily
      font.pixelSize: Theme.body
      font.bold: true
    }
    Item { id: corner; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; width: childrenRect.width; height: childrenRect.height }
  }

  Flickable {
    id: scroll
    width: parent.width
    // Five and a half events, so that one sees there are more; on a low screen fewer, but never less than two.
    height: Math.min(contentHeight, Theme.space(265), Math.max(Theme.space(105), list.room - head.height - 1 - 2 * list.spacing))
    contentHeight: day.height
    clip: true
    boundsBehavior: Flickable.StopAtBounds
    interactive: contentHeight > height

    // Here the wheel never turns the month above, at either end too.
    WheelHandler {
      onWheel: function(wheel) { scroll.contentY = Math.max(0, Math.min(scroll.contentHeight - scroll.height, scroll.contentY - (wheel.pixelDelta.y || wheel.angleDelta.y / 2))) }
    }

    DayView {
      id: day
      width: parent.width - (scroll.interactive ? Theme.space(10) : 0)
      texts: list.texts
      events: list.events
      calendars: list.calendars
      dayKey: list.dayKey
      foreground: list.foreground
      fontFamily: list.fontFamily
      onPicked: function(event) { list.picked(event) }
      onJoined: function(url) { list.joined(url) }
    }
    Rectangle {
      parent: scroll
      visible: scroll.interactive
      anchors.right: parent.right
      width: Theme.space(4)
      radius: width / 2
      color: Qt.alpha(list.foreground, 0.3)
      y: scroll.visibleArea.yPosition * scroll.height
      height: scroll.visibleArea.heightRatio * scroll.height
    }
  }
}
