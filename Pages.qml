import QtQuick
import "kit"

// The pages beside the month: the agenda, one event, and the accounts, each with what its buttons do.
Column {
  id: pages

  required property var core  // Calendar.qml
  property var texts
  property var dateLocale
  property int agendaDays: 7
  property color foreground
  property string fontFamily
  readonly property string title: core.view === "calendars" ? texts.t("calendars") : core.view === "agenda" ? texts.t("agenda")
    : core.view === "event" ? texts.t(!eventForm.existing ? "new" : eventForm.locked ? "details" : "edit") : ""
  // A field with the keyboard keeps the window's own keys out of the way.
  readonly property bool typing: core.view === "event" || calendarsView.typing
  signal daysChosen(int days)
  signal signInOpens()  // the accounts window is about to open, over or under this one

  Binding { target: pages.core; property: "form"; value: eventForm }

  AgendaView {
    visible: core.view === "agenda"
    width: parent.width
    texts: pages.texts
    eventsByDay: core.eventsByDay
    calendars: core.calendars
    todayKey: core.todayKey
    days: pages.agendaDays
    dateLocale: pages.dateLocale
    foreground: pages.foreground
    fontFamily: pages.fontFamily
    onPicked: function(event) { core.openEvent(event) }
    onJoined: function(url) { core.join(url) }
    onDaysChosen: function(days) { pages.daysChosen(days) }
  }

  EventForm {
    id: eventForm
    visible: core.view === "event"
    width: parent.width
    texts: pages.texts
    calendars: core.writableCalendars
    allCalendars: core.allCalendars
    people: core.people
    dateLocale: pages.dateLocale
    weekStart: core.weekStart
    busy: core.busy
    foreground: pages.foreground
    fontFamily: pages.fontFamily
    onClosed: core.goBack()
    onSaved: function(calendar, uid, fields) {
      core.changeEvent(uid === "" ? ["create", calendar] : ["update", calendar, uid], fields)
    }
    onDeleted: function(calendar, uid, notify) { core.changeEvent(["delete", calendar, uid], { notify: notify }) }
    onAnswered: function(calendar, uid, answer) { core.changeEvent(["answer", calendar, uid], { answer: answer }) }
    onJoined: function(url) { core.join(url) }
  }

  CalendarsView {
    id: calendarsView
    readonly property bool shown: core.view === "calendars"
    onShownChanged: if (shown) reset()
    visible: shown
    width: parent.width
    texts: pages.texts
    list: core.allCalendars
    busy: core.busy
    signingIn: core.signingIn
    syncing: core.syncing
    missing: core.missingPackages
    keyringRuns: core.keyringRuns
    books: core.books
    reading: core.readingPeople
    onBookChosen: function(id) { core.chooseBook(id) }
    onInstallRequested: core.checkPackages("install")
    foreground: pages.foreground
    fontFamily: pages.fontFamily

    function tell(answer, success) {
      askPrimary = answer.error === "primary-password"
      noticeIsError = !!answer.error && !askPrimary
      notice = askPrimary ? "" : answer.error ? pages.texts.t("error." + answer.error, pages.texts.t("error.failed")) : success
      core.focusWanted()
    }
    onSwitched: function(id, on) {
      core.changeCalendars([on ? "enable" : "disable", id], "", function(answer) {
        calendarsView.tell(answer, "")
        if (on && !answer.error) core.syncCalendars(60)
      })
    }
    onPasswordEntered: function(id, password) {
      core.changeCalendars(["set-password", id], password, function(answer) {
        calendarsView.tell(answer, pages.texts.t("passwordChanged"))
        if (answer.error) return
        calendarsView.asking = ""
        core.syncCalendars(0)
      })
    }
    onRenamed: function(id, name, account) {
      core.changeCalendars([account ? "rename-account" : "rename", id], name, function(answer) {
        calendarsView.tell(answer, "")
        if (!answer.error) calendarsView.asking = ""
      })
    }
    onSyncRequested: core.syncCalendars(0)
    onFindRequested: function(id) {
      core.changeCalendars(["find", id], "", function(answer) {
        var count = answer.error ? 0 : answer.calendars.length
        calendarsView.tell(answer, count === 0 ? pages.texts.t("noneFound") : pages.texts.tn("added", count).arg(Theme.number(count)))
        if (count > 0) core.syncCalendars(0)
      })
    }
    onChanged: function(command) {
      core.changeCalendars(command, "", function(answer) {
        calendarsView.tell(answer, "")
        if (!answer.error) calendarsView.asking = ""
        if (command[0] === "server" && !answer.error) core.syncCalendars(0)
      })
    }
    refused: core.refusedAccounts
    onLeftOut: function(account) {
      core.changeCalendars(["leave-out"], JSON.stringify({ service: account.service, user: account.user }), function(answer) { calendarsView.tell(answer, "") })
    }
    removed: core.removedAccounts
    onAddedBack: function(account) {
      core.changeCalendars(["add-back"], JSON.stringify({ service: account.service, user: account.user }), function(answer) {
        var count = answer.error ? 0 : answer.calendars.length
        calendarsView.tell(answer, pages.texts.tn("added", count).arg(Theme.number(count)))
        if (!answer.error) core.syncCalendars(0)
      })
    }
    onLinkEntered: function(url) {
      core.changeCalendars(["add"], JSON.stringify({ url: url }), function(answer) {
        var count = answer.error ? 0 : answer.calendars.length
        calendarsView.tell(answer, pages.texts.tn("added", count).arg(Theme.number(count)))
        if (answer.error) return
        calendarsView.adding = ""
        calendarsView.clearFields()
        core.syncCalendars(0)
      })
    }
    onOnlineRequested: askOnline(["online"])
    onSignInRequested: function(id) { askOnline(["sign-in", id]) }

    function askOnline(command) {
      if (core.signingIn) { core.stopAskingOnline(); return }
      notice = ""
      pages.signInOpens()
      core.askOnline(command, function(answer) {
        var count = answer.error ? 0 : answer.calendars.length
        calendarsView.tell(answer, command[0] === "sign-in" ? "" : pages.texts.tn("added", count).arg(Theme.number(count)))
        if (answer.error) return
        calendarsView.adding = ""
        core.syncCalendars(0)
      })
    }
    onImportRequested: function(primary) {
      core.changeCalendars(primary === "" ? ["import"] : ["import", "--primary-password"], primary, function(answer) {
        calendarsView.tell(answer, pages.texts.t("imported"))
        if (!answer.error) calendarsView.adding = ""
        if (!answer.error) core.syncCalendars(0)
      })
    }
  }
}
