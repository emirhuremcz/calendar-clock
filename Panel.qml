import QtQuick
import Quickshell
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons
import qs.Ui
import "Model.js" as Model
import "Events.js" as Events

// The clock's calendar popup: a month grid with ISO week numbers, built to
// sit beside the weather panel — same hero-over-detail composition, same
// spacing scale, same small-caps labels.
//
// The grid is a read-out rather than a picker: today is the only marked
// day, and the only thing that moves is which month is on screen —
// chevrons, the scroll wheel, and the arrow keys all step it.
//
// BarWidget.qml owns the bar label and hands this panel the button to
// anchor against.
Panel {
  id: root
  moduleName: "omarchy.clock"
  ipcTarget: "omarchy.clock"
  manageIpc: false

  property var anchorItem: null

  // The bar tracks the widget mounted in its slot — BarWidget.qml — not this
  // nested panel. Everything the bar identifies a panel by has to be that
  // widget: the popout coordinator (and with it the open-panel dot under the
  // pill) compares against `slot.activeItem`, and switchPanelFrom looks the
  // slot up the same way.
  property var hostWidget: null
  readonly property var barIdentity: hostWidget || root

  // ---- Today. The wall clock keeps this honest across midnight so the
  //      highlight rolls over without the panel being reopened.
  property date today: new Date()
  readonly property string todayKey: Model.keyForDate(today)

  // The month on screen. Stepping moves this and nothing else: the grid is
  // a read-out, not a picker, so there is no per-day cursor to keep in sync.
  property int viewYear: today.getFullYear()
  property int viewMonth: today.getMonth()
  // A wheel notch steps one month, and a touchpad adds up its smaller deltas
  // until they make a notch's worth.
  property real wheelAccumulator: 0

  // Local noon, so a first of the month with no midnight (Havana, April 2012)
  // still names its own month; UTC would name the previous one west of Greenwich.
  readonly property date viewDate: new Date(viewYear, viewMonth, 1, 12)
  readonly property bool viewingCurrentMonth: viewYear === today.getFullYear() && viewMonth === today.getMonth()

  // Pinned to today, not to the month being browsed — stepping through the
  // calendar does not change how much of the year is gone.
  readonly property real yearDone: Model.yearProgress(today.getFullYear(), today.getMonth(), today.getDate())
  readonly property int yearDonePercent: Model.yearProgressPercent(today.getFullYear(), today.getMonth(), today.getDate())

  // Memento mori, for anyone who goes looking: double-tapping the year bar
  // asks for a birth year and a life expectancy, and a second bar tracks one
  // against the other. A birth year rather than an age, so it keeps counting
  // on its own. Without one the bar stays hidden.
  readonly property int birthYear: Model.parseBirthYear(setting("birthYear", 0), today.getFullYear())
  readonly property int age: Model.ageFromBirthYear(birthYear, today.getFullYear())
  readonly property int lifeExpectancy: Model.parseLifeExpectancy(setting("lifeExpectancy", 0))
  readonly property real lifeDone: Model.lifeProgress(age, lifeExpectancy)
  readonly property int lifeDonePercent: Model.lifeProgressPercent(age, lifeExpectancy)
  property bool editingLife: false

  // Unset falls through to the locale's own first day, so a fresh install
  // starts out matching the rest of the desktop rather than a hardcoded
  // convention. Clicking the grid's "W" heading writes the choice back to
  // shell.json.
  readonly property int weekStart: Model.normalizedWeekStart(setting("weekStartDay", null), labelLocale.firstDayOfWeek)
  // Names and the default week start follow the Omarchy language rather than
  // the system locale, which only catches up at the next login.
  readonly property var labelLocale: Qt.locale(Commons.I18n.formatLocale)
  // Qt's MMMM is the genitive form ("октября"), right beside a day but not
  // in a month heading, so the title takes the standalone name ("октябрь")
  // and lets each language order it against the year.
  readonly property string monthYearLabel: Commons.I18n.t("clock.monthYear")
    .arg(labelLocale.standaloneMonthName(viewMonth, Locale.LongFormat))
    .arg(viewDate.toLocaleDateString(labelLocale, "yyyy"))
  readonly property string nextWeekStartLabel: labelLocale.dayName(Model.toggledWeekStart(weekStart), Locale.LongFormat)
  readonly property var weekdays: Model.weekdayOrder(weekStart)
  readonly property var weeks: Model.monthGrid(viewYear, viewMonth, weekStart, todayKey)


  // ---- Events. events.py reads them for the six weeks on screen and a
  //      month to either side, so a step shows its dots at once.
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

  readonly property int agendaDays: [1, 7, 30].indexOf(Number(setting("agendaDays", 7))) >= 0 ? Number(setting("agendaDays", 7)) : 7

  // What the panel shows: month, day, agenda, event or calendars.
  property string view: "month"
  property string viewDay: ""  // the day whose events are open under the month
  property string backTo: "month"

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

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
    Qt.callLater(function() { if (panel.loadedContent) panel.loadedContent.forceActiveFocus() })
  }

  function goBack() {
    root.view = root.view === "event" ? root.backTo : "month"
    root.focusPanel()
  }

  // It starts today, and the month around today brings the events of the next 30 days.
  function showAgenda() {
    root.goToToday()
    root.view = "agenda"
  }

  // Its events open under the month; the same day again closes them.
  function pickDay(day) { root.viewDay = root.viewDay === day ? "" : day }

  function newEvent(day) {
    root.backTo = root.view === "agenda" ? "agenda" : "month"
    root.view = "event"
    var now = new Date()
    var hour = day === root.todayKey ? Math.min(23, now.getHours() + 1) : 9
    panel.loadedContent.form.startNew(day, hour)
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
      panel.loadedContent.form.startEdit(answer)
      root.loadPeople()
    })
  }

  // The change is in the local copy once edit.py answers, so it shows at once;
  // sending it can take its time, or wait for a connection.
  function changeEvent(args, fields) {
    var form = panel.loadedContent.form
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
    root.close()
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

  // Guarded so the widget renders before the bar is injected (the bar-widget
  // contract instantiates it bare).
  readonly property color contentForeground: bar ? bar.foreground : Commons.Color.foreground
  readonly property string contentFontFamily: bar ? bar.fontFamily : Style.font.family

  readonly property int cellWidth: Style.space(52)
  readonly property int cellHeight: Style.space(34)
  readonly property int cellSpacing: Style.space(2)
  readonly property int weekColumnWidth: Style.space(32)
  readonly property int gutterWidth: Style.space(14)

  function open() {
    refresh()
    root.loadEvents()
    root.pickUpAccounts()
    root.syncCalendars(60)
    root.controller.show()
  }

  function close() {
    // Dismissing the panel mid-edit would otherwise leave the inputs up,
    // waiting behind a closed popup for the next time it opens.
    if (root.editingLife) root.cancelEditingLife()
    root.controller.hide()
    root.view = "month"
    root.viewDay = ""
  }

  function toggle() {
    if (root.opened) root.close()
    else root.open()
  }

  function switchPanel(direction) {
    if (root.bar && typeof root.bar.switchPanelFrom === "function")
      return root.bar.switchPanelFrom(root.barIdentity, direction)
    return false
  }

  function refresh() {
    root.today = new Date()
    root.goToToday()
  }

  // The same catch-up for the calendar's own clock, which is how today moves
  // after a sleep that crossed midnight. Its onDateChanged keeps a browsed
  // month, where refresh() would send it back to today.
  function resync() {
    clock.resync()
  }

  function goToToday() {
    root.viewYear = today.getFullYear()
    root.viewMonth = today.getMonth()
  }

  function moveMonth(delta) {
    var next = Model.stepMonth(viewYear, viewMonth, delta)
    root.viewYear = next.year
    root.viewMonth = next.month
  }

  function moveYear(delta) {
    moveMonth(delta * 12)
  }

  // Applied locally first so the panel redraws on the click itself; the
  // shell.json write comes back through the bar as the same value. With no
  // writable entry (the widget is not in the layout) it stays a session-only
  // preference rather than doing nothing. The host widget builds its own
  // entry when the label format is cycled, so it has to be kept in step or
  // it would write this key straight back out from a stale copy.
  function persistSettings(values) {
    var entry = { id: root.moduleName }
    for (var existing in root.settings) if (existing !== "id") entry[existing] = root.settings[existing]
    for (var key in values) entry[key] = values[key]

    root.settings = entry
    if (root.hostWidget && "settings" in root.hostWidget) root.hostWidget.settings = entry
    if (root.bar && root.bar.shell && typeof root.bar.shell.updateEntryInline === "function")
      root.bar.shell.updateEntryInline(root.moduleName, entry)
  }

  function setWeekStart(day) {
    var next = Model.normalizedWeekStart(day, root.weekStart)
    if (next === root.weekStart) return
    persistSettings({ weekStartDay: Model.weekStartSettingName(next) })
  }

  function startEditingLife() {
    root.editingLife = true
    Qt.callLater(function() {
      var content = panel.loadedContent
      if (!content) return
      var bornField = content.bornField
      var expectancyField = content.expectancyField
      bornField.text = root.birthYear > 0 ? String(root.birthYear) : ""
      expectancyField.text = String(root.lifeExpectancy)
      bornField.selectAll()
      bornField.forceActiveFocus()
    })
  }

  function cancelEditingLife() {
    root.editingLife = false
    Qt.callLater(function() { if (panel.loadedContent) panel.loadedContent.forceActiveFocus() })
  }

  // Shared by both fields: Tab hops to the other one, Enter commits the pair,
  // Escape drops the lot.
  function handleLifeKey(event, other) {
    if (event.key === Qt.Key_Escape) {
      root.cancelEditingLife()
      event.accepted = true
    } else if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) {
      root.commitLife()
      event.accepted = true
    } else if (event.key === Qt.Key_Tab || event.key === Qt.Key_Backtab) {
      other.selectAll()
      other.forceActiveFocus()
      event.accepted = true
    }
  }

  // Double-tapping the life bar puts it away again. The expectancy stays in
  // the config so setting a birth year again brings your own number back
  // rather than the default.
  function clearLife() {
    if (root.birthYear <= 0) return
    persistSettings({ birthYear: 0 })
  }

  function commitLife() {
    var content = panel.loadedContent
    if (!content) return
    var bornField = content.bornField
    var expectancyField = content.expectancyField
    var born = Model.parseBirthYear(bornField.text, today.getFullYear())
    var span = Model.parseLifeExpectancy(expectancyField.text)
    if (born !== root.birthYear || span !== root.lifeExpectancy)
      persistSettings({ birthYear: born, lifeExpectancy: span })
    cancelEditingLife()
  }

  function toggleWeekStart() {
    setWeekStart(Model.toggledWeekStart(root.weekStart))
  }

  // English short day names, matching the rest of the interface.
  function weekdayLabel(weekday) {
    return String(labelLocale.dayName(weekday, Locale.ShortFormat)).toUpperCase()
  }

  WallClock {
    id: clock
    onDateChanged: {
      if (Model.keyForDate(clock.date) === String(root.todayKey)) return
      var followToday = root.viewingCurrentMonth
      root.today = clock.date
      if (followToday) root.goToToday()
    }
  }

  KeyboardPanel {
    id: panel
    anchorItem: root.anchorItem
    owner: root.barIdentity
    bar: root.bar
    open: root.opened
    // Anchor under the widget rather than the middle of the bar, so the
    // popup follows wherever the widget is placed.
    centerOnBar: false
    focusTarget: panel.loadedContent
    contentWidth: panel.fittedContentWidth(Style.space(560))
    contentHeight: panel.fittedContentHeight(panel.loadedContentHeight)

    content: PanelKeyCatcher {
      id: keyCatcher
      property alias bornField: bornField
      property alias expectancyField: expectancyField
      property alias form: eventForm
      implicitHeight: root.view === "month" ? calendarColumn.implicitHeight : viewColumn.implicitHeight
      anchors.fill: parent
      blocked: root.editingLife || root.view === "event" || calendarsView.typing
      onMoveRequested: function(dx, dy) {
        if (root.view !== "month") return
        if (dx !== 0) root.moveMonth(dx)
        if (dy !== 0) root.moveYear(dy)
      }
      onActivateRequested: if (root.view === "month") root.goToToday()
      onCloseRequested: { if (root.view !== "month") root.goBack(); else if (root.viewDay !== "") root.viewDay = ""; else root.close() }
      onTabRequested: function(direction) { root.switchPanel(direction) }
      onTextKey: function(t) {
        if (root.view !== "month") return
        if (t === "[") root.moveMonth(-1)
        else if (t === "]") root.moveMonth(1)
        else if (t === "{") root.moveYear(-1)
        else if (t === "}") root.moveYear(1)
        else if (t === "t" || t === "T") root.goToToday()
        else if (t === "w" || t === "W") root.toggleWeekStart()
      }

      Flickable {
        id: calendarScroll
        anchors.fill: parent
        contentWidth: calendarColumn.width
        contentHeight: keyCatcher.implicitHeight
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        interactive: contentHeight > height || contentWidth > width

        Column {
          id: calendarColumn
          // Never narrower than the grid. The popup width is capped to what
          // the screen allows, and a fixed seven-column grid would otherwise
          // lose its last days off the edge instead of scrolling.
          width: Math.max(calendarScroll.width, gridColumn.width)
          visible: root.view === "month"
          spacing: Style.space(8)

          // ---- Hero: today, centered. Once the view has stepped back
          //      it is also the way home — clicking the date you are
          //      looking for beats hunting for a reset button.
          Item {
            width: parent.width
            height: heroRow.height

            // The calendars and their switches.
            PanelActionButton {
              anchors.right: calendarsButton.left
              anchors.top: parent.top
              iconText: "󰉹"
              tooltipText: strings.t("agenda")
              foreground: root.contentForeground
              fontFamily: root.contentFontFamily
              onClicked: root.showAgenda()
            }
            PanelActionButton {
              id: calendarsButton
              anchors.right: parent.right
              anchors.top: parent.top
              iconText: "󰒓"
              tooltipText: strings.t("calendars")
              foreground: root.trouble !== "" ? Commons.Color.urgent : root.contentForeground
              fontFamily: root.contentFontFamily
              onClicked: { calendarsView.reset(); root.view = "calendars"; root.checkPackages(""); root.loadPeople() }
            }

            Row {
              id: heroRow
              anchors.horizontalCenter: parent.horizontalCenter
              spacing: Style.space(22)

              Text {
                // Baseline-aligned, not center-aligned: "July 26" carries a
                // descender, so centering the two boxes leaves the icon
                // sitting visibly low against the digits.
                anchors.baseline: heroDate.baseline
                text: "󰃭"
                color: heroMouse.containsMouse
                  ? Style.hoverStateColor(root.contentForeground, Commons.Color.accent)
                  : root.contentForeground
                font.family: root.contentFontFamily
                // Decorative, and deliberately outside the Style.font.*
                // scale. Sized so the glyph reads at the cap height of the
                // date beside it rather than towering over it.
                font.pixelSize: 48
              }

              Text {
                id: heroDate
                textFormat: Text.PlainText
                anchors.verticalCenter: parent.verticalCenter
                text: root.today.toLocaleDateString(root.labelLocale, Commons.I18n.t("clock.dayMonthFormat"))
                color: heroMouse.containsMouse
                  ? Style.hoverStateColor(root.contentForeground, Commons.Color.accent)
                  : root.contentForeground
                font.family: root.contentFontFamily
                font.pixelSize: 52
                font.bold: true
              }
            }

            MouseArea {
              id: heroMouse
              x: heroRow.x
              y: heroRow.y
              width: heroRow.width
              height: heroRow.height
              enabled: !root.viewingCurrentMonth
              hoverEnabled: enabled
              cursorShape: Qt.PointingHandCursor
              onClicked: root.goToToday()

              PanelToolTip {
                visible: heroMouse.containsMouse
                text: Commons.I18n.t("clock.backToToday")
                fontFamily: root.contentFontFamily
              }
            }
          }

          // ---- Year progress, doubling as the rule under the hero:
          //      a plain hairline said nothing, and whole days done
          //      over days in the year says the same thing louder.
          Item {
            width: parent.width
            height: yearBlock.y + yearBlock.height

            Item {
              id: yearBlock
              y: Style.space(6)
              anchors.horizontalCenter: parent.horizontalCenter
              width: gridColumn.width
              height: Math.max(yearLabel.implicitHeight, Style.space(10))

              TapHandler {
                enabled: !root.editingLife
                onDoubleTapped: root.startEditingLife()
              }

              Row {
                visible: root.editingLife
                anchors.horizontalCenter: parent.horizontalCenter
                anchors.verticalCenter: parent.verticalCenter
                spacing: Style.space(10)

                Text {
                  anchors.verticalCenter: parent.verticalCenter
                  text: Commons.I18n.t("clock.born")
                  textFormat: Text.PlainText
                  color: Qt.darker(root.contentForeground, 1.5)
                  font.family: root.contentFontFamily
                  font.pixelSize: Style.font.bodySmall
                  font.letterSpacing: 1
                }

                TextField {
                  id: bornField
                  width: Style.space(70)
                  anchors.verticalCenter: parent.verticalCenter
                  placeholderText: Commons.I18n.t("clock.year")
                  foreground: root.contentForeground
                  font.family: root.contentFontFamily
                  inputMethodHints: Qt.ImhDigitsOnly

                  Keys.onPressed: function(event) { root.handleLifeKey(event, expectancyField) }
                }

                Text {
                  anchors.verticalCenter: parent.verticalCenter
                  anchors.verticalCenterOffset: 0
                  leftPadding: Style.space(6)
                  text: Commons.I18n.t("clock.liveTo")
                  textFormat: Text.PlainText
                  color: Qt.darker(root.contentForeground, 1.5)
                  font.family: root.contentFontFamily
                  font.pixelSize: Style.font.bodySmall
                  font.letterSpacing: 1
                }

                TextField {
                  id: expectancyField
                  width: Style.space(60)
                  anchors.verticalCenter: parent.verticalCenter
                  placeholderText: "90"
                  foreground: root.contentForeground
                  font.family: root.contentFontFamily
                  inputMethodHints: Qt.ImhDigitsOnly

                  Keys.onPressed: function(event) { root.handleLifeKey(event, bornField) }
                }
              }

              Text {
                id: yearLabel
                textFormat: Text.PlainText
                visible: !root.editingLife
                anchors.left: parent.left
                anchors.verticalCenter: parent.verticalCenter
                text: Commons.I18n.formatNumber(root.today.getFullYear())
                color: Qt.darker(root.contentForeground, 1.5)
                font.family: root.contentFontFamily
                font.pixelSize: Style.font.bodySmall
                font.letterSpacing: 1
              }

              Text {
                id: yearPercent
                textFormat: Text.PlainText
                visible: !root.editingLife
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                text: Commons.I18n.formatNumber(root.yearDonePercent) + "%"
                color: root.contentForeground
                font.family: root.contentFontFamily
                font.pixelSize: Style.font.bodySmall
              }

              Rectangle {
                id: yearTrack
                visible: !root.editingLife
                anchors.left: yearLabel.right
                anchors.right: yearPercent.left
                anchors.leftMargin: Style.space(12)
                anchors.rightMargin: Style.space(12)
                anchors.verticalCenter: parent.verticalCenter
                height: Style.space(6)
                radius: Style.cornerRadius > 0 ? height / 2 : 0
                color: Qt.rgba(root.contentForeground.r, root.contentForeground.g, root.contentForeground.b, 0.12)

                Rectangle {
                  width: Math.round(parent.width * root.yearDone)
                  height: parent.height
                  radius: parent.radius
                  color: Style.selectedStateColor(root.contentForeground, Commons.Color.accent)

                  Behavior on width { NumberAnimation { duration: Style.duration(160); easing.type: Easing.OutCubic } }
                }
              }
            }
          }

          // ---- Memento mori. Only here once someone has gone looking and
          //      given an age; the same rail as the year above it, measured
          //      against a nominal lifetime.
          Item {
            visible: root.birthYear > 0
            width: parent.width
            height: visible ? lifeBlock.height : 0

            Item {
              id: lifeBlock
              anchors.horizontalCenter: parent.horizontalCenter
              width: gridColumn.width
              height: Math.max(lifeLabel.implicitHeight, Style.space(10))

              Text {
                id: lifeLabel
                anchors.left: parent.left
                anchors.verticalCenter: parent.verticalCenter
                text: Commons.I18n.t("clock.life")
                textFormat: Text.PlainText
                color: Qt.darker(root.contentForeground, 1.5)
                font.family: root.contentFontFamily
                font.pixelSize: Style.font.bodySmall
                font.letterSpacing: 1
              }

              Text {
                id: lifePercent
                textFormat: Text.PlainText
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                text: Commons.I18n.formatNumber(root.lifeDonePercent) + "%"
                color: root.contentForeground
                font.family: root.contentFontFamily
                font.pixelSize: Style.font.bodySmall
              }

              Rectangle {
                anchors.left: lifeLabel.right
                anchors.right: lifePercent.left
                anchors.leftMargin: Style.space(12)
                anchors.rightMargin: Style.space(12)
                anchors.verticalCenter: parent.verticalCenter
                height: Style.space(6)
                radius: Style.cornerRadius > 0 ? height / 2 : 0
                color: Qt.rgba(root.contentForeground.r, root.contentForeground.g, root.contentForeground.b, 0.12)

                Rectangle {
                  width: Math.round(parent.width * root.lifeDone)
                  height: parent.height
                  radius: parent.radius
                  color: Style.selectedStateColor(root.contentForeground, Commons.Color.accent)

                  Behavior on width { NumberAnimation { duration: Style.duration(160); easing.type: Easing.OutCubic } }
                }
              }

              TapHandler {
                onDoubleTapped: root.clearLife()
              }

              MouseArea {
                id: lifeMouse
                anchors.fill: parent
                hoverEnabled: true
                acceptedButtons: Qt.NoButton

                PanelToolTip {
                  visible: lifeMouse.containsMouse
                  text: "Memento Mori"
                  fontFamily: root.contentFontFamily
                }
              }
            }
          }

          // ---- Month grid: week numbers down a gutter on the left, then
          //      the seven day columns. Always six rows, so the popup is
          //      exactly as tall in February as it is in August.
          Item {
            width: parent.width
            height: gridColumn.y + gridColumn.height

            WheelHandler {
              onWheel: function(event) {
                var wheel = Util.wheelSteps(root.wheelAccumulator, event.angleDelta.y)
                root.wheelAccumulator = wheel.remainder
                if (wheel.steps !== 0) root.moveMonth(-wheel.steps)
              }
            }

            Column {
              id: gridColumn
              // The meter above is a solid rule; the grid needs room to
              // read as its own block rather than hanging off it.
              y: Style.space(18)
              anchors.horizontalCenter: parent.horizontalCenter
              spacing: Style.space(3)

              Row {
                id: headerRow
                spacing: root.cellSpacing

                // The week-number heading doubles as the week-start toggle.
                // It is the one control in the panel whose meaning is not
                // self-evident, so it carries a tooltip naming the day the
                // click will switch to.
                Rectangle {
                  width: root.weekColumnWidth
                  height: Style.space(16)
                  radius: Style.cornerRadius
                  color: weekStartMouse.containsMouse
                    ? Style.hoverFillFor(root.contentForeground, Commons.Color.accent)
                    : "transparent"

                  Text {
                    anchors.centerIn: parent
                    textFormat: Text.PlainText
                    text: Commons.I18n.t("clock.weekShort")
                    color: weekStartMouse.containsMouse
                      ? Style.hoverStateColor(root.contentForeground, Commons.Color.accent)
                      : Qt.darker(root.contentForeground, 1.9)
                    font.family: root.contentFontFamily
                    font.pixelSize: Style.font.caption
                    font.letterSpacing: 1
                    font.bold: true
                  }

                  MouseArea {
                    id: weekStartMouse
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: root.toggleWeekStart()
                  }

                  PanelToolTip {
                    visible: weekStartMouse.containsMouse
                    text: Commons.I18n.t("clock.startWeeksOn").arg(root.nextWeekStartLabel)
                    fontFamily: root.contentFontFamily
                  }
                }

                Item {
                  width: root.gutterWidth
                  height: Style.space(16)
                }

                Repeater {
                  model: root.weekdays

                  Text {
                    textFormat: Text.PlainText
                    required property var modelData
                    width: root.cellWidth
                    height: Style.space(16)
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                    text: root.weekdayLabel(modelData)
                    color: Qt.darker(root.contentForeground, 1.5)
                    font.family: root.contentFontFamily
                    font.pixelSize: Style.font.caption
                    font.letterSpacing: 1
                    font.bold: true
                  }
                }
              }

              Repeater {
                model: root.weeks

                Row {
                  required property var modelData
                  spacing: root.cellSpacing

                  Text {
                    textFormat: Text.PlainText
                    width: root.weekColumnWidth
                    height: root.cellHeight
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                    text: Commons.I18n.formatNumber(modelData.week)
                    color: Qt.darker(root.contentForeground, 1.9)
                    font.family: root.contentFontFamily
                    font.pixelSize: Style.font.caption
                  }

                  Item {
                    width: root.gutterWidth
                    height: root.cellHeight
                  }

                  Repeater {
                    model: modelData.days

                    Rectangle {
                      id: dayCell
                      required property var modelData
                      readonly property var dayEvents: root.eventsByDay[modelData.key] || []

                      width: root.cellWidth
                      height: root.cellHeight
                      radius: Style.cornerRadius
                      // Today is outlined, not filled: a lit-up block shouts
                      // over a grid this quiet.
                      readonly property bool chosen: modelData.key === root.viewDay
                      color: chosen ? Style.selectionFillFor(root.contentForeground, Commons.Color.accent) : dayHover.hovered
                        ? Style.hoverFillFor(root.contentForeground, Commons.Color.accent)
                        : "transparent"
                      border.width: modelData.today ? Style.spacing.hairline : 0
                      border.color: Style.normalBorderFor(root.contentForeground, Commons.Color.accent)

                      Text {
                        textFormat: Text.PlainText
                        anchors.centerIn: parent
                        text: Commons.I18n.formatNumber(modelData.day)
                        color: modelData.inMonth
                          ? (modelData.weekend ? Qt.darker(root.contentForeground, 1.45) : root.contentForeground)
                          : Qt.darker(root.contentForeground, 2.2)
                        font.family: root.contentFontFamily
                        font.pixelSize: Style.font.body
                        font.bold: modelData.today
                      }

                      // One dot for each calendar with something that day.
                      Row {
                        anchors.horizontalCenter: parent.horizontalCenter
                        anchors.bottom: parent.bottom
                        anchors.bottomMargin: Style.space(3)
                        spacing: Style.space(3)
                        opacity: dayCell.modelData.inMonth ? 1 : 0.45

                        Repeater {
                          model: Events.dotColors(dayCell.dayEvents, root.calendars, 5)

                          Rectangle {
                            required property var modelData
                            width: Style.space(4)
                            height: width
                            radius: width / 2
                            color: modelData
                          }
                        }
                      }

                      HoverHandler { id: dayHover; cursorShape: Qt.PointingHandCursor }
                      TapHandler { onTapped: root.pickDay(dayCell.modelData.key) }

                      EventsToolTip {
                        visible: dayHover.hovered && !dayCell.chosen && dayCell.dayEvents.length > 0
                        events: dayCell.dayEvents
                        calendars: root.calendars
                        texts: strings
                        dayKey: dayCell.modelData.key
                        fontFamily: root.contentFontFamily
                      }
                    }
                  }
                }
              }
            }

            // Hairline down the week-number gutter, drawn only beside the
            // day rows so it does not cut through the header band. Placed
            // by x, so it follows the rows to the right edge when mirrored.
            Rectangle {
              readonly property real gutterOffset: root.weekColumnWidth + root.cellSpacing + Math.round((root.gutterWidth - width) / 2)
              x: LayoutMirroring.enabled
                ? gridColumn.x + gridColumn.width - gutterOffset - width
                : gridColumn.x + gutterOffset
              y: gridColumn.y + headerRow.height + gridColumn.spacing
              width: Style.spacing.hairline
              height: gridColumn.height - headerRow.height - gridColumn.spacing
              color: root.contentForeground
              opacity: 0.1
            }
          }

          // Said only when something is wrong; an empty month stays quiet.
          Text {
            visible: root.trouble !== ""
            anchors.horizontalCenter: parent.horizontalCenter
            textFormat: Text.PlainText
            text: root.trouble
            color: Commons.Color.urgent
            font.family: root.contentFontFamily
            font.pixelSize: Style.font.caption
          }

          // ---- Month stepping, spanning the grid it drives. The chevrons
          //      sit on the grid's outer bounds, the same edges the year
          //      rail above uses, so the row reads as the panel's other
          //      full-width rail instead of a cluster floating in space.
          //      The label is centered and fixed-width, so it holds still
          //      from "MAY" to "SEPTEMBER".
          Item {
            width: parent.width
            height: monthNav.height

            Item {
              id: monthNav
              anchors.horizontalCenter: parent.horizontalCenter
              width: gridColumn.width
              height: monthLabel.implicitHeight + Style.space(10)

              Text {
                id: monthLabel
                textFormat: Text.PlainText
                anchors.horizontalCenter: parent.horizontalCenter
                anchors.verticalCenter: parent.verticalCenter
                // Fixed width so the chevrons hold still between a
                // "MAY 2026" and a "SEPTEMBER 2026".
                width: Style.space(130)
                horizontalAlignment: Text.AlignHCenter
                text: root.monthYearLabel.toUpperCase()
                color: Qt.darker(root.contentForeground, 1.4)
                font.family: root.contentFontFamily
                font.pixelSize: Style.font.body
                font.letterSpacing: 1
              }

              PanelActionButton {
                // Pulled out by the button's own padding so the glyph, not
                // its hit box, lines up with the "2026" on the year rail.
                anchors.left: parent.left
                anchors.leftMargin: -Style.space(8)
                anchors.verticalCenter: parent.verticalCenter
                // Previous points back along the reading direction.
                iconText: Commons.I18n.rightToLeft ? "󰅂" : "󰅁"
                tooltipText: Commons.I18n.t("clock.previousMonth")
                foreground: root.contentForeground
                fontFamily: root.contentFontFamily
                onClicked: root.moveMonth(-1)
              }

              PanelActionButton {
                anchors.right: parent.right
                anchors.rightMargin: -Style.space(8)
                anchors.verticalCenter: parent.verticalCenter
                iconText: Commons.I18n.rightToLeft ? "󰅁" : "󰅂"
                tooltipText: Commons.I18n.t("clock.nextMonth")
                foreground: root.contentForeground
                fontFamily: root.contentFontFamily
                onClicked: root.moveMonth(1)
              }
            }
          }

          DayList {
            width: parent.width
            texts: strings
            events: root.eventsByDay[root.viewDay] || []
            calendars: root.calendars
            dayKey: root.viewDay
            dateLocale: root.labelLocale
            foreground: root.contentForeground
            fontFamily: root.contentFontFamily
            onPicked: function(event) { root.openEvent(event) }
            onJoined: function(url) { root.join(url) }

            PanelActionButton {
              visible: root.writableCalendars.length > 0
              iconText: "󰐕"
              tooltipText: strings.t("new")
              foreground: root.contentForeground
              fontFamily: root.contentFontFamily
              onClicked: root.newEvent(root.viewDay)
            }
          }
        }

        // ---- Everything but the month.
        Column {
          id: viewColumn
          visible: root.view !== "month"
          width: calendarScroll.width
          spacing: Style.space(14)

          Item {
            width: parent.width
            height: Math.max(backButton.height, viewTitle.implicitHeight)

            PanelActionButton {
              id: backButton
              anchors.left: parent.left
              anchors.verticalCenter: parent.verticalCenter
              iconText: Commons.I18n.rightToLeft ? "󰅂" : "󰅁"
              tooltipText: strings.t("back")
              foreground: root.contentForeground
              fontFamily: root.contentFontFamily
              onClicked: root.goBack()
            }

            Text {
              id: viewTitle
              anchors.left: backButton.right
              anchors.leftMargin: Style.space(8)
              anchors.right: addButton.left
              anchors.verticalCenter: parent.verticalCenter
              textFormat: Text.PlainText
              elide: Text.ElideRight
              text: {
                if (root.view === "calendars") return strings.t("calendars")
                if (root.view === "agenda") return strings.t("agenda")
                return root.view === "event" ? strings.t(!eventForm.existing ? "new" : eventForm.locked ? "details" : "edit") : ""
              }
              color: root.contentForeground
              font.family: root.contentFontFamily
              font.pixelSize: Style.font.subtitle
              font.bold: true
            }

            PanelActionButton {
              id: addButton
              anchors.right: parent.right
              anchors.verticalCenter: parent.verticalCenter
              visible: root.view === "agenda" && root.writableCalendars.length > 0
              iconText: "󰐕"
              tooltipText: strings.t("new")
              foreground: root.contentForeground
              fontFamily: root.contentFontFamily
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
            foreground: root.contentForeground
            fontFamily: root.contentFontFamily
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
            foreground: root.contentForeground
            fontFamily: root.contentFontFamily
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
            foreground: root.contentForeground
            fontFamily: root.contentFontFamily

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
                calendarsView.tell(answer, count === 0 ? strings.t("noneFound") : strings.tn("added", count).arg(Commons.I18n.formatNumber(count)))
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
                calendarsView.tell(answer, strings.tn("added", count).arg(Commons.I18n.formatNumber(count)))
                if (!answer.error) root.syncCalendars(0)
              })
            }
            onLinkEntered: function(url) {
              root.changeCalendars(["add"], JSON.stringify({ url: url }), function(answer) {
                var count = answer.error ? 0 : answer.calendars.length
                calendarsView.tell(answer, strings.tn("added", count).arg(Commons.I18n.formatNumber(count)))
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
              notice = ""
              onlineHelper.run(["accounts.py"].concat(command), "", function(answer) {
                if (answer.error === "cancelled") return
                root.eventsStale = true
                root.loadEvents()
                var count = answer.error ? 0 : answer.calendars.length
                calendarsView.tell(answer, command[0] === "sign-in" ? "" : strings.tn("added", count).arg(Commons.I18n.formatNumber(count)))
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
    }
  }
}
