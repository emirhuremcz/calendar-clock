import QtQuick
import Quickshell
import Quickshell.Io
import "kit"
import "Model.js" as Model
import "Events.js" as Events

// Everything inside the window. What talks to the scripts and connects the pages is the
// same as in Omarchy's Panel.qml; the month around it is drawn here.
FocusScope {
  id: root

  property bool opened: false
  property int agendaDays: 7
  property var weekStartSetting: null  // 0 is Sunday; null follows the language
  signal settingChanged(string name, var value)
  signal closeRequested()

  function persistSettings(values) { for (var name in values) root.settingChanged(name, values[name]) }

  WallClock { id: clock; step: 60000; onDateChanged: {
    if (Model.keyForDate(date) === root.todayKey) return
    var follow = root.viewYear === root.today.getFullYear() && root.viewMonth === root.today.getMonth()
    root.today = date
    if (follow) root.goToToday()
  } }
  property date today: new Date()
  readonly property string todayKey: Model.keyForDate(today)
  property int viewYear: today.getFullYear()
  property int viewMonth: today.getMonth()
  readonly property var labelLocale: Qt.locale(strings.dateLocale)
  readonly property int weekStart: Model.normalizedWeekStart(weekStartSetting, labelLocale.firstDayOfWeek % 7)
  readonly property var weeks: Model.monthGrid(viewYear, viewMonth, weekStart, todayKey)

  Words { id: strings; directory: Qt.resolvedUrl("i18n") }

  function goToToday() { viewYear = today.getFullYear(); viewMonth = today.getMonth() }
  function moveMonth(delta) { var next = Model.stepMonth(viewYear, viewMonth, delta); viewYear = next.year; viewMonth = next.month }
  function showCalendars() { calendarsView.reset(); root.view = "calendars"; root.checkPackages(""); root.loadPeople() }

  function dayTitle(key, format) {
    var p = key.split("-")
    return p.length < 3 ? "" : new Date(Number(p[0]), Number(p[1]) - 1, Number(p[2]), 12).toLocaleDateString(root.labelLocale, format)
  }

  onOpenedChanged: {
    if (!opened) { root.view = "month"; root.viewDay = ""; return }
    Theme.askAccent()
    root.today = new Date()
    clock.resync()
    root.goToToday()
    root.loadEvents()
    root.pickUpAccounts()
    root.syncCalendars(60)
    root.focusPanel()
  }

  property var eventsByDay: ({})
  property var calendars: ({})
  property bool eventsFailed: false
  property string wantedRange: ""
  property string loadingRange: ""
  property bool eventsStale: false
  property var allCalendars: []
  property var refusedAccounts: []
  property var removedAccounts: []
  readonly property var writableCalendars: allCalendars.filter(function(entry) { return entry.canWrite })
  // The worst thing to say about the calendars, or nothing.
  readonly property string trouble: {
    if (eventsFailed) return strings.t("unavailable")
    var states = allCalendars.filter(function(entry) { return entry.enabled }).map(function(entry) { return entry.status })
    var order = ["password", "server", "network"]
    for (var i = 0; i < order.length; i++) {
      var at = states.indexOf(order[i])
      if (at >= 0) {
        var name = allCalendars.filter(function(entry) { return entry.enabled && entry.status === order[i] })[0].name
        return name + ": " + strings.t("status." + order[i])
      }
    }
    return ""
  }


  // What the panel shows: month, day, agenda, event or calendars.
  property string view: "month"
  property string viewDay: ""  // the day whose events are open under the month
  property string backTo: "month"

  function loadEvents() {
    var before = Model.stepMonth(viewYear, viewMonth, -1)
    var after = Model.stepMonth(viewYear, viewMonth, 1)
    var first = Model.monthGrid(before.year, before.month, weekStart, "")[0].days[0].key
    var last = Model.monthGrid(after.year, after.month, weekStart, "")[5].days[6].key
    root.wantedRange = first + " " + last
    if (!eventsProc.running) root.startLoading()
  }

  function startLoading() {
    root.loadingRange = root.wantedRange
    root.eventsStale = false
    eventsProc.command = ["python3", "-B", root.script("events.py")].concat(root.loadingRange.split(" "))
    eventsProc.running = true
  }

  function script(name) {
    return decodeURIComponent(String(Qt.resolvedUrl(name)).replace(/^file:\/\//, ""))
  }

  // sync.py takes a lock and looks at its last try, so the bars of several
  // screens asking at once still make one sync.
  function syncCalendars(olderThan) {
    if (syncProc.running) {
      // A change made while a sync is under way needs one of its own after it.
      if (olderThan === 0) root.syncAgain = true
      return
    }
    root.syncAgain = false
    syncProc.command = ["python3", "-B", root.script("sync.py"), "--if-older", String(olderThan)]
    syncProc.running = true
  }

  function applyEvents(raw) {
    var data = null
    try { data = JSON.parse(raw) } catch (e) { data = null }
    if (!data || data.error) {
      root.eventsFailed = true
      return
    }
    root.eventsFailed = false
    root.calendars = data.calendars
    root.eventsByDay = Events.byDay(data.events)
    root.allCalendars = data.all
    root.refusedAccounts = data.refused
    root.removedAccounts = data.leftOut
  }

  function showMonth() {
    root.view = "month"
    root.focusPanel()
  }

  function focusPanel() {
    Qt.callLater(function() { keys.forceActiveFocus() })
  }

  function goBack() {
    root.view = root.view === "event" ? root.backTo : "month"
    root.focusPanel()
  }

  // It starts today, and the month around today brings the events of the next 30 days.
  function showAgenda() {
    root.goToToday()
    root.view = "agenda"
    root.focusPanel()
  }

  // Its events open under the month; the same day again closes them.
  function pickDay(day) { root.viewDay = root.viewDay === day ? "" : day }

  function newEvent(day) {
    root.backTo = root.view === "agenda" ? "agenda" : "month"
    root.view = "event"
    var now = new Date()
    var hour = day === root.todayKey ? Math.min(23, now.getHours() + 1) : 9
    eventForm.startNew(day, hour)
    root.loadPeople()
  }

  function openEvent(event) {
    if (helper.busy) return
    var from = root.view
    helper.run(["events.py", "show", event.calendar, event.uid], "", function(answer) {
      if (!root.opened || root.view !== from) return
      if (answer.error) { root.eventsStale = true; root.loadEvents(); return }
      root.backTo = from
      root.view = "event"
      eventForm.startEdit(answer)
      root.loadPeople()
    })
  }

  // The change is in the local copy once edit.py answers, so it shows at once;
  // sending it can take its time, or wait for a connection.
  function changeEvent(args, fields) {
    var form = eventForm
    form.error = ""
    helper.run(["edit.py"].concat(args), JSON.stringify(fields), function(answer) {
      if (answer.error) { form.error = strings.t("error." + answer.error, "") !== "" ? answer.error : "failed"; return }
      // Gone from the screen at once, so going back does not land on an empty day.
      if (args[0] === "delete") root.eventsByDay = Events.withoutEvent(root.eventsByDay, args[1], args[2])
      root.eventsStale = true
      root.loadEvents()
      root.syncCalendars(0)
      root.goBack()
    })
  }

  function join(url) {
    Quickshell.execDetached(["xdg-open", url])
    root.closeRequested()
  }

  function changeCalendars(args, line, onDone) {
    helper.run(["accounts.py"].concat(args), line, function(answer) {
      root.eventsStale = true
      root.loadEvents()
      onDone(answer)
    })
  }

  Helper { id: helper }

  // Apart from the other, since it waits for the accounts window for minutes.
  Helper { id: onlineHelper }

  // New accounts in Online Accounts come in by themselves. While another change is
  // being made here it can wait for the next time.
  function pickUpAccounts() {
    if (helper.busy || onlineHelper.busy) return
    pickUpHelper.run(["accounts.py", "pick-up"], "", function(answer) {
      if (!answer.error && answer.calendars.length > 0) root.syncCalendars(0)
      if (!root.opened) return
      root.eventsStale = true
      root.loadEvents()
    })
  }

  Helper { id: pickUpHelper }

  // The address book for the guests: at once what is kept, then what is new.
  property var people: []
  property var books: []

  function keepPeople(answer) {
    if (!answer.people) return
    root.people = answer.people
    root.books = answer.books
  }

  function loadPeople() {
    contactsHelper.run(["contacts.py"], "", function(answer) {
      root.keepPeople(answer)
      contactsHelper.run(["contacts.py", "refresh"], "", root.keepPeople)
    })
  }

  Helper { id: contactsHelper }

  property var missingPackages: []
  property bool keyringRuns: true

  function checkPackages(command) {
    packagesHelper.run(["packages.py"].concat(command === "" ? [] : [command]), "", function(answer) { root.missingPackages = answer.missing || []; root.keyringRuns = answer.keyring !== false })
  }

  Helper { id: packagesHelper }

  // Notices when the terminal is done installing.
  Timer {
    interval: 5000
    repeat: true
    running: root.opened && root.view === "calendars" && (root.missingPackages.length > 0 || !root.keyringRuns)
    onTriggered: root.checkPackages("")
  }

  onViewMonthChanged: { viewDay = ""; if (root.opened) Qt.callLater(root.loadEvents) }
  onViewYearChanged: { viewDay = ""; if (root.opened) Qt.callLater(root.loadEvents) }

  Process {
    id: eventsProc
    stdout: StdioCollector {
      waitForEnd: true
      onStreamFinished: root.applyEvents(text)
    }
    // Another month may have been asked for while this one was being read.
    onExited: if (root.eventsStale || root.wantedRange !== root.loadingRange) Qt.callLater(root.startLoading)
  }

  Process {
    id: syncProc
    stdout: StdioCollector {}
    onExited: {
      if (root.syncAgain) Qt.callLater(function() { root.syncCalendars(0) })
      root.checkReminders()
      if (!root.opened) return
      root.eventsStale = true
      root.loadEvents()
    }
  }

  // ---- Reminders. reminders.py sends what is due and names the next moment;
  //      every sync asks again, so a new event's reminder is not missed.
  property bool syncAgain: false

  function checkReminders() {
    if (remindersProc.running) return
    remindersProc.command = ["python3", "-B", root.script("reminders.py")]
    remindersProc.running = true
  }

  Process {
    id: remindersProc
    stdout: StdioCollector {
      waitForEnd: true
      onStreamFinished: {
        var next = 0
        try { next = Number(JSON.parse(text).next) || 0 } catch (e) { next = 0 }
        var wait = next * 1000 - Date.now()
        // Further off than the next sync is not worth a timer.
        reminderTimer.stop()
        if (next > 0 && wait < 900000) {
          reminderTimer.interval = Math.max(1000, wait + 500)
          reminderTimer.start()
        }
      }
    }
  }

  Timer {
    id: reminderTimer
    onTriggered: root.checkReminders()
  }

  // Every ten minutes; a little under, so the last try never looks too recent.
  Timer {
    interval: 600000
    running: true
    repeat: true
    triggeredOnStart: true
    onTriggered: { root.pickUpAccounts(); root.syncCalendars(540) }
  }


  implicitHeight: view === "month" ? month.implicitHeight : page.implicitHeight

  // Has the keyboard while no field does; a hidden field would keep it otherwise.
  Item { id: keys; focus: true }
  Keys.onPressed: function(event) {
    if (event.key === Qt.Key_Escape) { if (root.view !== "month") root.goBack(); else if (root.viewDay !== "") root.viewDay = ""; else root.closeRequested() }
    else if (root.view !== "month") return
    else if (event.key === Qt.Key_Left || event.key === Qt.Key_BracketLeft) root.moveMonth(-1)
    else if (event.key === Qt.Key_Right || event.key === Qt.Key_BracketRight) root.moveMonth(1)
    else if (event.key === Qt.Key_Up) root.moveMonth(-12)
    else if (event.key === Qt.Key_Down) root.moveMonth(12)
    else if (event.key === Qt.Key_T || event.key === Qt.Key_Return) root.goToToday()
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
    visible: root.view === "month"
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
        text: root.dayTitle(root.todayKey, strings.t("dayFormat"))
        font.pixelSize: Theme.title
        TapHandler { onTapped: root.goToToday() }
        HoverHandler { cursorShape: Qt.PointingHandCursor }
      }
      Row {
        id: buttons
        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        spacing: Theme.space(2)
        IconButton { icon: "list"; tip: strings.t("agenda"); onClicked: root.showAgenda() }
        IconButton { icon: "settings"; tip: strings.t("calendars"); foreground: root.trouble !== "" ? Theme.urgent : Theme.foreground; onClicked: root.showCalendars() }
      }
    }

    Item {
      width: parent.width
      height: Theme.space(30)
      IconButton { anchors.left: parent.left; icon: "left"; onClicked: root.moveMonth(-1) }
      Label {
        anchors.centerIn: parent
        text: root.labelLocale.standaloneMonthName(root.viewMonth, Locale.LongFormat) + " " + root.viewYear
        font.capitalization: Font.Capitalize
        font.bold: true
      }
      IconButton { anchors.right: parent.right; icon: "right"; onClicked: root.moveMonth(1) }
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
        model: { var cells = []; root.weeks.forEach(function(week) { cells.push({ week: week.week }); week.days.forEach(function(day) { cells.push(day) }) }); return cells }

        Rectangle {
          id: cell
          required property var modelData
          readonly property bool isDay: modelData.key !== undefined
          readonly property var dayEvents: isDay ? root.eventsByDay[modelData.key] || [] : []
          width: isDay ? grid.cellWidth : grid.weekWidth
          height: Theme.space(40)
          radius: Theme.cornerRadius
          readonly property bool chosen: isDay && modelData.key === root.viewDay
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
              model: Events.dotColors(cell.dayEvents, root.calendars, 5)
              Rectangle { required property var modelData; width: Theme.space(5); height: width; radius: width / 2; color: modelData }
            }
          }
          HoverHandler { id: over; enabled: cell.isDay; cursorShape: Qt.PointingHandCursor }
          TapHandler { enabled: cell.isDay; onTapped: root.pickDay(cell.modelData.key) }
          EventsToolTip {
            visible: over.hovered && !cell.chosen && cell.dayEvents.length > 0
            events: cell.dayEvents
            calendars: root.calendars
            texts: strings
            dayKey: cell.isDay ? cell.modelData.key : ""
          }
        }
      }
      WheelHandler { property real turned: 0; onWheel: function(wheel) { turned += wheel.angleDelta.y; if (Math.abs(turned) >= 120) { root.moveMonth(turned > 0 ? -1 : 1); turned = 0 } } }
    }

    DayList {
      width: parent.width
      texts: strings
      events: root.eventsByDay[root.viewDay] || []
      calendars: root.calendars
      dayKey: root.viewDay
      dateLocale: root.labelLocale
      foreground: Theme.foreground
      fontFamily: Theme.family
      onPicked: function(event) { root.openEvent(event) }
      onJoined: function(url) { root.join(url) }
      IconButton { visible: root.writableCalendars.length > 0; icon: "add"; tip: strings.t("new"); onClicked: root.newEvent(root.viewDay) }
    }

    Label {
      visible: root.trouble !== ""
      width: parent.width
      horizontalAlignment: Text.AlignHCenter
      wrapMode: Text.Wrap
      text: root.trouble
      color: Theme.urgent
      font.pixelSize: Theme.caption
    }
  }

  Column {
    id: page
    visible: root.view !== "month"
    width: root.width
    spacing: Theme.space(14)

    Item {
      width: parent.width
      height: Theme.space(30)
      IconButton { id: back; anchors.left: parent.left; icon: "left"; tip: strings.t("back"); onClicked: root.goBack() }
      Label {
        anchors.left: back.right
        anchors.leftMargin: Theme.space(8)
        anchors.right: addButton.left
        anchors.verticalCenter: parent.verticalCenter
        elide: Text.ElideRight
        font.pixelSize: Theme.subtitle
        font.bold: true
        text: root.view === "calendars" ? strings.t("calendars") : root.view === "agenda" ? strings.t("agenda")
          : root.view === "event" ? strings.t(!eventForm.existing ? "new" : eventForm.locked ? "details" : "edit") : ""
      }
      IconButton {
        id: addButton
        anchors.right: parent.right
        visible: root.view === "agenda" && root.writableCalendars.length > 0
        icon: "add"
        tip: strings.t("new")
        onClicked: root.newEvent(root.todayKey)
      }
    }

    AgendaView {
      visible: root.view === "agenda"
      width: parent.width
      texts: strings
      eventsByDay: root.eventsByDay
      calendars: root.calendars
      todayKey: root.todayKey
      days: root.agendaDays
      dateLocale: root.labelLocale
      foreground: Theme.foreground
      fontFamily: Theme.family
      onPicked: function(event) { root.openEvent(event) }
      onJoined: function(url) { root.join(url) }
      onDaysChosen: function(days) { root.persistSettings({ agendaDays: days }) }
    }

    EventForm {
      id: eventForm
      visible: root.view === "event"
      width: parent.width
      texts: strings
      calendars: root.writableCalendars
      allCalendars: root.allCalendars
      people: root.people
      dateLocale: root.labelLocale
      weekStart: root.weekStart
      busy: helper.busy
      foreground: Theme.foreground
      fontFamily: Theme.family
      onClosed: root.goBack()
      onSaved: function(calendar, uid, fields) {
        root.changeEvent(uid === "" ? ["create", calendar] : ["update", calendar, uid], fields)
      }
      onDeleted: function(calendar, uid, notify) { root.changeEvent(["delete", calendar, uid], { notify: notify }) }
      onAnswered: function(calendar, uid, answer) { root.changeEvent(["answer", calendar, uid], { answer: answer }) }
      onJoined: function(url) { root.join(url) }
    }

    CalendarsView {
      id: calendarsView
      visible: root.view === "calendars"
      width: parent.width
      texts: strings
      list: root.allCalendars
      busy: helper.busy
      signingIn: onlineHelper.busy
      syncing: syncProc.running
      missing: root.missingPackages
      keyringRuns: root.keyringRuns
      books: root.books
      reading: contactsHelper.busy
      onBookChosen: function(id) { contactsHelper.run(["contacts.py", "default"], id, root.keepPeople) }
      onInstallRequested: root.checkPackages("install")
      foreground: Theme.foreground
      fontFamily: Theme.family

      function tell(answer, success) {
        askPrimary = answer.error === "primary-password"
        noticeIsError = !!answer.error && !askPrimary
        notice = askPrimary ? "" : answer.error ? strings.t("error." + answer.error, strings.t("error.failed")) : success
        root.focusPanel()
      }
      onSwitched: function(id, on) {
        root.changeCalendars([on ? "enable" : "disable", id], "", function(answer) {
          calendarsView.tell(answer, "")
          if (on && !answer.error) root.syncCalendars(60)
        })
      }
      onPasswordEntered: function(id, password) {
        root.changeCalendars(["set-password", id], password, function(answer) {
          calendarsView.tell(answer, strings.t("passwordChanged"))
          if (answer.error) return
          calendarsView.asking = ""
          root.syncCalendars(0)
        })
      }
      onRenamed: function(id, name, account) {
        root.changeCalendars([account ? "rename-account" : "rename", id], name, function(answer) {
          calendarsView.tell(answer, "")
          if (!answer.error) calendarsView.asking = ""
        })
      }
      onSyncRequested: root.syncCalendars(0)
      onFindRequested: function(id) {
        root.changeCalendars(["find", id], "", function(answer) {
          var count = answer.error ? 0 : answer.calendars.length
          calendarsView.tell(answer, count === 0 ? strings.t("noneFound") : strings.tn("added", count).arg(Theme.number(count)))
          if (count > 0) root.syncCalendars(0)
        })
      }
      onChanged: function(command) {
        root.changeCalendars(command, "", function(answer) {
          calendarsView.tell(answer, "")
          if (!answer.error) calendarsView.asking = ""
          if (command[0] === "server" && !answer.error) root.syncCalendars(0)
        })
      }
      refused: root.refusedAccounts
      onLeftOut: function(account) {
        root.changeCalendars(["leave-out"], JSON.stringify({ service: account.service, user: account.user }), function(answer) { calendarsView.tell(answer, "") })
      }
      removed: root.removedAccounts
      onAddedBack: function(account) {
        root.changeCalendars(["add-back"], JSON.stringify({ service: account.service, user: account.user }), function(answer) {
          var count = answer.error ? 0 : answer.calendars.length
          calendarsView.tell(answer, strings.tn("added", count).arg(Theme.number(count)))
          if (!answer.error) root.syncCalendars(0)
        })
      }
      onLinkEntered: function(url) {
        root.changeCalendars(["add"], JSON.stringify({ url: url }), function(answer) {
          var count = answer.error ? 0 : answer.calendars.length
          calendarsView.tell(answer, strings.tn("added", count).arg(Theme.number(count)))
          if (answer.error) return
          calendarsView.adding = ""
          calendarsView.clearFields()
          root.syncCalendars(0)
        })
      }
      onOnlineRequested: askOnline(["online"])
      onSignInRequested: function(id) { askOnline(["sign-in", id]) }

      function askOnline(command) {
        if (onlineHelper.busy) { onlineHelper.cancel(); return }
        // This window lies over everything and would keep the mouse from the accounts window.
        Quickshell.execDetached(["notify-send", "--app-name=Calendar Clock", "--icon=x-office-calendar", "--expire-time=20000", "--", strings.t("onlineAccounts"), strings.t("onlineAccountsHint")])
        root.closeRequested()
        notice = ""
        onlineHelper.run(["accounts.py"].concat(command), "", function(answer) {
          if (answer.error === "cancelled") return
          root.eventsStale = true
          root.loadEvents()
          var count = answer.error ? 0 : answer.calendars.length
          calendarsView.tell(answer, command[0] === "sign-in" ? "" : strings.tn("added", count).arg(Theme.number(count)))
          if (answer.error) return
          calendarsView.adding = ""
          root.syncCalendars(0)
        })
      }
      onImportRequested: function(primary) {
        root.changeCalendars(primary === "" ? ["import"] : ["import", "--primary-password"], primary, function(answer) {
          calendarsView.tell(answer, strings.t("imported"))
          if (!answer.error) calendarsView.adding = ""
          if (!answer.error) root.syncCalendars(0)
        })
      }
    }
  }
}
