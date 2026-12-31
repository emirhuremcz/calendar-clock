import QtQuick
import Quickshell
import Quickshell.Io
import "Model.js" as Model
import "Events.js" as Events

// All that a window with the calendar knows and does, without a look of its own: which day and page
// are on screen, the events, syncing, reminders, and every change. Omarchy's Panel.qml and the window
// of the others, arch/Main.qml, each draw a month around one of these; Pages.qml shows the rest.
Item {
  id: core

  // From the window.
  property bool opened: false
  property var texts
  property int weekStart: 1
  // Set by Pages.qml while it is there.
  property var form: null

  signal focusWanted()  // the window's own keys should work again
  signal closeWanted()

  readonly property bool busy: helper.busy
  readonly property bool signingIn: onlineHelper.busy
  readonly property bool syncing: syncProc.running
  readonly property bool readingPeople: contactsHelper.busy

  property date today: new Date()
  readonly property string todayKey: Model.keyForDate(today)
  // The month on screen.
  property int viewYear: today.getFullYear()
  property int viewMonth: today.getMonth()
  readonly property var weeks: Model.monthGrid(viewYear, viewMonth, weekStart, todayKey)

  function goToToday() {
    core.viewYear = today.getFullYear()
    core.viewMonth = today.getMonth()
  }

  function moveMonth(delta) {
    var next = Model.stepMonth(viewYear, viewMonth, delta)
    core.viewYear = next.year
    core.viewMonth = next.month
  }

  // Past midnight. A month that was picked stays; this one goes along.
  function dayCame(date) {
    if (Model.keyForDate(date) === core.todayKey) return
    var follow = core.viewYear === core.today.getFullYear() && core.viewMonth === core.today.getMonth()
    core.today = date
    if (follow) core.goToToday()
  }

  // When the window opens, and when it closes.
  function start() {
    core.today = new Date()
    core.goToToday()
    core.loadEvents()
    core.pickUpAccounts()
    core.syncCalendars(60)
  }

  function rest() {
    core.view = "month"
    core.viewDay = ""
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
    if (eventsFailed) return core.texts.t("unavailable")
    var states = allCalendars.filter(function(entry) { return entry.enabled }).map(function(entry) { return entry.status })
    var order = ["password", "server", "network"]
    for (var i = 0; i < order.length; i++) {
      var at = states.indexOf(order[i])
      if (at >= 0) {
        var name = allCalendars.filter(function(entry) { return entry.enabled && entry.status === order[i] })[0].name
        return name + ": " + core.texts.t("status." + order[i])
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
    core.wantedRange = first + " " + last
    if (!eventsProc.running) core.startLoading()
  }

  function startLoading() {
    core.loadingRange = core.wantedRange
    core.eventsStale = false
    eventsProc.command = ["python3", "-B", core.script("events.py")].concat(core.loadingRange.split(" "))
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
      if (olderThan === 0) core.syncAgain = true
      return
    }
    core.syncAgain = false
    syncProc.command = ["python3", "-B", core.script("sync.py"), "--if-older", String(olderThan)]
    syncProc.running = true
  }

  function applyEvents(raw) {
    var data = null
    try { data = JSON.parse(raw) } catch (e) { data = null }
    if (!data || data.error) {
      core.eventsFailed = true
      return
    }
    core.eventsFailed = false
    core.calendars = data.calendars
    core.eventsByDay = Events.byDay(data.events)
    core.allCalendars = data.all
    core.refusedAccounts = data.refused
    core.removedAccounts = data.leftOut
  }

  function showMonth() {
    core.view = "month"
    core.focusWanted()
  }

  function goBack() {
    core.view = core.view === "event" ? core.backTo : "month"
    core.focusWanted()
  }

  // It starts today, and the month around today brings the events of the next 30 days.
  function showAgenda() {
    core.goToToday()
    core.view = "agenda"
    core.focusWanted()
  }

  function showCalendars() {
    core.view = "calendars"
    core.checkPackages("")
    core.loadPeople()
  }

  // One step back: from a page, then the day under the month, then the window.
  function leave() {
    if (core.view !== "month") core.goBack()
    else if (core.viewDay !== "") core.viewDay = ""
    else core.closeWanted()
  }

  // Its events open under the month; the same day again closes them.
  function pickDay(day) { core.viewDay = core.viewDay === day ? "" : day }

  // From the right button: the day opens too, so the new event is seen in it afterwards.
  function newEventOn(day) {
    core.viewDay = day
    core.newEvent(day)
  }

  function newEvent(day) {
    core.backTo = core.view === "agenda" ? "agenda" : "month"
    core.view = "event"
    var now = new Date()
    var hour = day === core.todayKey ? Math.min(23, now.getHours() + 1) : 9
    core.form.startNew(day, hour)
    core.loadPeople()
  }

  function openEvent(event) {
    if (helper.busy) return
    var from = core.view
    helper.run(["events.py", "show", event.calendar, event.uid], "", function(answer) {
      if (!core.opened || core.view !== from) return
      if (answer.error) { core.eventsStale = true; core.loadEvents(); return }
      core.backTo = from
      core.view = "event"
      core.form.startEdit(answer)
      core.loadPeople()
    })
  }

  // The change is in the local copy once edit.py answers, so it shows at once;
  // sending it can take its time, or wait for a connection.
  function changeEvent(args, fields) {
    var form = core.form
    form.error = ""
    helper.run(["edit.py"].concat(args), JSON.stringify(fields), function(answer) {
      if (answer.error) { form.error = core.texts.t("error." + answer.error, "") !== "" ? answer.error : "failed"; return }
      // Gone from the screen at once, so going back does not land on an empty day.
      if (args[0] === "delete") core.eventsByDay = Events.withoutEvent(core.eventsByDay, args[1], args[2])
      core.eventsStale = true
      core.loadEvents()
      core.syncCalendars(0)
      core.goBack()
    })
  }

  function join(url) {
    Quickshell.execDetached(["xdg-open", url])
    core.closeWanted()
  }

  function changeCalendars(args, line, onDone) {
    helper.run(["accounts.py"].concat(args), line, function(answer) {
      core.eventsStale = true
      core.loadEvents()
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
      if (!answer.error && answer.calendars.length > 0) core.syncCalendars(0)
      if (!core.opened) return
      core.eventsStale = true
      core.loadEvents()
    })
  }

  Helper { id: pickUpHelper }

  // The address book for the guests: at once what is kept, then what is new.
  property var people: []
  property var books: []

  function keepPeople(answer) {
    if (!answer.people) return
    core.people = answer.people
    core.books = answer.books
  }

  function loadPeople() {
    contactsHelper.run(["contacts.py"], "", function(answer) {
      core.keepPeople(answer)
      contactsHelper.run(["contacts.py", "refresh"], "", core.keepPeople)
    })
  }

  Helper { id: contactsHelper }

  property var missingPackages: []
  property bool keyringRuns: true

  function checkPackages(command) {
    packagesHelper.run(["packages.py"].concat(command === "" ? [] : [command]), "", function(answer) { core.missingPackages = answer.missing || []; core.keyringRuns = answer.keyring !== false })
  }

  Helper { id: packagesHelper }

  // Notices when the terminal is done installing.
  Timer {
    interval: 5000
    repeat: true
    running: core.opened && core.view === "calendars" && (core.missingPackages.length > 0 || !core.keyringRuns)
    onTriggered: core.checkPackages("")
  }

  onViewMonthChanged: { viewDay = ""; if (core.opened) Qt.callLater(core.loadEvents) }
  onViewYearChanged: { viewDay = ""; if (core.opened) Qt.callLater(core.loadEvents) }

  Process {
    id: eventsProc
    stdout: StdioCollector {
      waitForEnd: true
      onStreamFinished: core.applyEvents(text)
    }
    // Another month may have been asked for while this one was being read.
    onExited: if (core.eventsStale || core.wantedRange !== core.loadingRange) Qt.callLater(core.startLoading)
  }

  Process {
    id: syncProc
    stdout: StdioCollector {}
    onExited: {
      if (core.syncAgain) Qt.callLater(function() { core.syncCalendars(0) })
      core.checkReminders()
      if (!core.opened) return
      core.eventsStale = true
      core.loadEvents()
    }
  }

  // ---- Reminders. reminders.py sends what is due and names the next moment;
  //      every sync asks again, so a new event's reminder is not missed.
  property bool syncAgain: false

  function checkReminders() {
    if (remindersProc.running) return
    remindersProc.command = ["python3", "-B", core.script("reminders.py")]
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
    onTriggered: core.checkReminders()
  }

  // Every ten minutes; a little under, so the last try never looks too recent.
  Timer {
    interval: 600000
    running: true
    repeat: true
    triggeredOnStart: true
    onTriggered: { core.pickUpAccounts(); core.syncCalendars(540) }
  }

  // ---- The accounts window, for minutes. The answer is passed on unless it was given up.
  function askOnline(command, onDone) {
    onlineHelper.run(["accounts.py"].concat(command), "", function(answer) {
      if (answer.error === "cancelled") return
      core.eventsStale = true
      core.loadEvents()
      onDone(answer)
    })
  }

  function stopAskingOnline() { onlineHelper.cancel() }

  function chooseBook(id) { contactsHelper.run(["contacts.py", "default"], id, core.keepPeople) }
}
