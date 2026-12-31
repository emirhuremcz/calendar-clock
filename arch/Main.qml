import QtQuick
import Quickshell
import "kit"
import "Model.js" as Model
import "Events.js" as Events

// Everything inside the window. The month is drawn here; what it shows and does is in
// Calendar.qml and Pages.qml, the same as in Omarchy's Panel.qml.
FocusScope {
  id: root

  property bool opened: false
  property int agendaDays: 7
  property real room: Infinity  // the highest it can be without scrolling
  property var weekStartSetting: null  // 0 is Sunday; null follows the language
  signal settingChanged(string name, var value)
  signal closeRequested()

  function persistSettings(values) { for (var name in values) root.settingChanged(name, values[name]) }

  WallClock { id: clock; step: 60000; onDateChanged: cal.dayCame(date) }
  readonly property var labelLocale: Qt.locale(strings.dateLocale)
  readonly property int weekStart: Model.normalizedWeekStart(weekStartSetting, labelLocale.firstDayOfWeek % 7)

  Words { id: strings; directory: Qt.resolvedUrl("i18n") }

  function dayTitle(key, format) {
    var p = key.split("-")
    return p.length < 3 ? "" : new Date(Number(p[0]), Number(p[1]) - 1, Number(p[2]), 12).toLocaleDateString(root.labelLocale, format)
  }

  onOpenedChanged: {
    if (!opened) { dayMenu.close(); cal.rest(); return }
    Theme.askAccent()
    clock.resync()
    cal.start()
    root.focusPanel()
  }

  readonly property string view: cal.view
  readonly property bool eventsFailed: cal.eventsFailed
  function showAgenda() { cal.showAgenda() }
  function focusPanel() { Qt.callLater(function() { keys.forceActiveFocus() }) }

  DayMenu {
    id: dayMenu
    texts: strings
    foreground: Theme.foreground
    fontFamily: Theme.family
    onAdding: function(day) { cal.newEventOn(day) }
    onDismissed: cal.focusWanted()
  }

  Calendar {
    id: cal
    opened: root.opened
    texts: strings
    weekStart: root.weekStart
    onFocusWanted: root.focusPanel()
    onCloseWanted: root.closeRequested()
  }

  implicitHeight: view === "month" ? month.implicitHeight : page.implicitHeight

  // Has the keyboard while no field does; a hidden field would keep it otherwise.
  Item { id: keys; focus: true }
  Keys.onPressed: function(event) {
    if (event.key === Qt.Key_Escape) cal.leave()
    else if (cal.view !== "month") return
    else if (event.key === Qt.Key_Left || event.key === Qt.Key_BracketLeft) cal.moveMonth(-1)
    else if (event.key === Qt.Key_Right || event.key === Qt.Key_BracketRight) cal.moveMonth(1)
    else if (event.key === Qt.Key_Up) cal.moveMonth(-12)
    else if (event.key === Qt.Key_Down) cal.moveMonth(12)
    else if (event.key === Qt.Key_T || event.key === Qt.Key_Return) cal.goToToday()
    else return
    event.accepted = true
  }

  component Label: Text {
    textFormat: Text.PlainText
    color: Theme.foreground
    font.family: Theme.family
    font.pixelSize: Theme.body
  }

  Column {
    id: month
    visible: cal.view === "month"
    width: root.width
    spacing: Theme.space(12)

    // Today, which is also the way back to it.
    Item {
      width: parent.width
      height: todayTitle.height

      Label {
        id: todayTitle
        anchors.left: parent.left
        anchors.right: buttons.left
        anchors.rightMargin: Theme.space(8)
        elide: Text.ElideRight
        text: root.dayTitle(cal.todayKey, strings.t("dayFormat"))
        font.pixelSize: Theme.title
        TapHandler { onTapped: cal.goToToday() }
        HoverHandler { cursorShape: Qt.PointingHandCursor }
      }
      Row {
        id: buttons
        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        spacing: Theme.space(2)
        IconButton { icon: "list"; tip: strings.t("agenda"); onClicked: cal.showAgenda() }
        IconButton { icon: "settings"; tip: strings.t("calendars"); foreground: cal.trouble !== "" ? Theme.urgent : Theme.foreground; onClicked: cal.showCalendars() }
      }
    }

    Item {
      width: parent.width
      height: Theme.space(30)
      IconButton { anchors.left: parent.left; icon: "left"; onClicked: cal.moveMonth(-1) }
      Label {
        anchors.centerIn: parent
        text: root.labelLocale.standaloneMonthName(cal.viewMonth, Locale.LongFormat) + " " + cal.viewYear
        font.capitalization: Font.Capitalize
        font.bold: true
      }
      IconButton { anchors.right: parent.right; icon: "right"; onClicked: cal.moveMonth(1) }
    }

    Grid {
      id: grid
      readonly property real weekWidth: Theme.space(34)
      readonly property real cellWidth: (width - weekWidth) / 7
      width: parent.width
      columns: 8

      Item { width: grid.weekWidth; height: Theme.space(22) }
      Repeater {
        model: Model.weekdayOrder(root.weekStart)
        Label {
          required property int modelData
          width: grid.cellWidth
          height: Theme.space(22)
          horizontalAlignment: Text.AlignHCenter
          text: root.labelLocale.standaloneDayName(modelData, Locale.ShortFormat)
          color: Theme.faint(Theme.foreground, 1.5)
          font.pixelSize: Theme.caption
          font.bold: true
        }
      }

      Repeater {
        // Week number and its days, one after the other: 48 cells.
        model: { var cells = []; cal.weeks.forEach(function(week) { cells.push({ week: week.week }); week.days.forEach(function(day) { cells.push(day) }) }); return cells }

        Rectangle {
          id: cell
          required property var modelData
          readonly property bool isDay: modelData.key !== undefined
          readonly property var dayEvents: isDay ? cal.eventsByDay[modelData.key] || [] : []
          width: isDay ? grid.cellWidth : grid.weekWidth
          height: Theme.space(40)
          radius: Theme.cornerRadius
          readonly property bool chosen: isDay && modelData.key === cal.viewDay
          color: chosen ? Theme.selectionFill(Theme.foreground) : over.hovered && isDay ? Theme.hoverFill(Theme.foreground) : "transparent"
          border.width: isDay && modelData.today ? 1 : 0
          border.color: Theme.accent

          Label {
            anchors.centerIn: parent
            anchors.verticalCenterOffset: cell.isDay ? -Theme.space(2) : 0
            text: cell.isDay ? cell.modelData.day : cell.modelData.week
            color: !cell.isDay ? Theme.faint(Theme.foreground, 2.4) : !cell.modelData.inMonth ? Theme.faint(Theme.foreground, 2.6) : cell.modelData.weekend ? Theme.faint(Theme.foreground, 1.45) : Theme.foreground
            font.pixelSize: cell.isDay ? Theme.body : Theme.caption
            font.bold: cell.isDay && cell.modelData.today
          }
          Row {
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: parent.bottom
            anchors.bottomMargin: Theme.space(4)
            spacing: Theme.space(3)
            opacity: cell.modelData.inMonth ? 1 : 0.45
            Repeater {
              model: Events.dotColors(cell.dayEvents, cal.calendars, 5)
              Rectangle { required property var modelData; width: Theme.space(5); height: width; radius: width / 2; color: modelData }
            }
          }
          HoverHandler { id: over; enabled: cell.isDay; cursorShape: Qt.PointingHandCursor; onHoveredChanged: if (hovered) dayMenu.passed(cell.modelData.key) }
          TapHandler { enabled: cell.isDay; onTapped: cal.pickDay(cell.modelData.key) }
          TapHandler { enabled: cell.isDay && cal.writableCalendars.length > 0; acceptedButtons: Qt.RightButton; onTapped: function(point) { dayMenu.openAt(cell, point.position, cell.modelData.key) } }
          EventsToolTip {
            visible: over.hovered && !cell.chosen && !dayMenu.visible && cell.dayEvents.length > 0
            events: cell.dayEvents
            calendars: cal.calendars
            texts: strings
            dayKey: cell.isDay ? cell.modelData.key : ""
          }
        }
      }
      WheelHandler { property real turned: 0; onWheel: function(wheel) { turned += wheel.angleDelta.y; if (Math.abs(turned) >= 120) { cal.moveMonth(turned > 0 ? -1 : 1); turned = 0 } } }
    }

    DayList {
      width: parent.width
      room: root.room - y - (cal.trouble !== "" ? Theme.space(30) : 0)
      texts: strings
      events: cal.eventsByDay[cal.viewDay] || []
      calendars: cal.calendars
      dayKey: cal.viewDay
      dateLocale: root.labelLocale
      foreground: Theme.foreground
      fontFamily: Theme.family
      onPicked: function(event) { cal.openEvent(event) }
      onJoined: function(url) { cal.join(url) }
      IconButton { visible: cal.writableCalendars.length > 0; icon: "add"; tip: strings.t("new"); onClicked: cal.newEvent(cal.viewDay) }
    }

    Label {
      visible: cal.trouble !== ""
      width: parent.width
      horizontalAlignment: Text.AlignHCenter
      wrapMode: Text.Wrap
      text: cal.trouble
      color: Theme.urgent
      font.pixelSize: Theme.caption
    }
  }

  Column {
    id: page
    visible: cal.view !== "month"
    width: root.width
    spacing: Theme.space(14)

    Item {
      width: parent.width
      height: Theme.space(30)
      IconButton { id: back; anchors.left: parent.left; icon: "left"; tip: strings.t("back"); onClicked: cal.goBack() }
      Label {
        anchors.left: back.right
        anchors.leftMargin: Theme.space(8)
        anchors.right: addButton.left
        anchors.verticalCenter: parent.verticalCenter
        elide: Text.ElideRight
        font.pixelSize: Theme.subtitle
        font.bold: true
        text: pages.title
      }
      IconButton {
        id: addButton
        anchors.right: parent.right
        visible: cal.view === "agenda" && cal.writableCalendars.length > 0
        icon: "add"
        tip: strings.t("new")
        onClicked: cal.newEvent(cal.todayKey)
      }
    }

    Pages {
      id: pages
      width: parent.width
      core: cal
      texts: strings
      dateLocale: root.labelLocale
      agendaDays: root.agendaDays
      foreground: Theme.foreground
      fontFamily: Theme.family
      onDaysChosen: function(days) { root.persistSettings({ agendaDays: days }) }
      onSignInOpens: {
        // This window lies over everything and would keep the mouse from the accounts window.
        Quickshell.execDetached(["notify-send", "--app-name=Calendar Clock", "--icon=x-office-calendar", "--expire-time=20000", "--", strings.t("onlineAccounts"), strings.t("onlineAccountsHint")])
        root.closeRequested()
      }
    }
  }
}
