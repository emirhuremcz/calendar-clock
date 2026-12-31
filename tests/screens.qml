import QtQuick
import "app" as App
import "app/Events.js" as Events

// Every screen at once with made-up events, for test_screens.py: draws them, types a guest and picks one.
Window {
  id: window
  width: 1760; height: 980; visible: true; color: "#1c1c1e"
  readonly property color ink: "#f2f2f2"
  readonly property var catalog: {
    var request = new XMLHttpRequest()
    request.open("GET", Qt.resolvedUrl("app/i18n/en.json"), false); request.send()
    return JSON.parse(request.responseText)
  }
  QtObject {
    id: words
    function t(key, fallback) { var v = window.catalog[key]; return v === undefined ? (fallback === undefined ? "MISSING " + key : fallback) : v }
    function tn(key, n) { var v = window.catalog[key]; return v === undefined ? "MISSING " + key : n === 1 ? v.one : v.other }
  }
  function entry(id, name, account, kind, color, more) {
    return Object.assign({ id: id, name: name, account: account, accountId: account, kind: kind, user: "ana@example.com", color: color, isDefault: false, offline: false, canChooseSource: false, enabled: true, canWrite: true, canInvite: true, status: "ok", pending: false }, more || {})
  }
  readonly property var list: [entry("w", "Work", "example.com", "webdav", "#7aa2f7", { isDefault: true }), entry("p", "Private", "Google", "google", "#9ece6a", { status: "password" }), entry("h", "Holidays", "Google", "google", "#e0af68", { enabled: false, canWrite: false })]
  readonly property var colors: ({ w: { name: "Work", color: "#7aa2f7" }, p: { name: "Private", color: "#9ece6a" } })
  function event(c, t, a, b, w) { return { calendar: c, uid: t, title: t, firstDay: "2026-12-24", lastDay: "2026-12-24", startTime: a, endTime: b, allDay: a === "", location: w || "", description: "" } }
  readonly property var day: [event("w", "<b>Standup</b>", "09:00", "09:30"), event("p", "Dinner", "19:00", "21:00", "Praha"), event("p", "Eve", "", "")]
  function guests(item) { if (item.pick && item.found !== undefined) return item; for (var i = 0; i < item.children.length; i++) { var f = guests(item.children[i]); if (f) return f } return null }

  Item {
    id: page
    anchors.fill: parent
    Row {
      x: 20; y: 20; spacing: 40
      Repeater {
        model: [{ openKind: "account", openId: "example.com", adding: "choose", missing: ["vdirsyncer"], keyringRuns: false, removed: [{ service: "google", user: "old@example.com" }] }, { openKind: "calendar", openId: "w", asking: "color", adding: "ics" }]
        App.CalendarsView {
          id: calendars
          required property var modelData
          width: 400; texts: words; list: window.list; foreground: window.ink; fontFamily: "monospace"
          books: [{ id: "a", name: "Work", count: 12, isDefault: true }]
          Component.onCompleted: { for (var key in modelData) calendars[key] = modelData[key] }
        }
      }
      Column {
        spacing: 30
        App.EventForm { id: form; width: 420; texts: words; calendars: window.list.slice(0, 2); allCalendars: window.list; people: [{ name: "Ana Marić", email: "ana@example.com" }, { name: "Petr", email: "petr@example.com" }]; foreground: window.ink; fontFamily: "monospace" }
        App.DayList { id: days; width: 420; texts: words; events: window.day.concat(window.day, window.day); calendars: window.colors; dayKey: "2026-12-24"; dateLocale: Qt.locale("en_GB"); foreground: window.ink; fontFamily: "monospace"; Rectangle { width: 20; height: 20; color: window.ink } }
      }
      App.AgendaView { id: agenda; width: 380; texts: words; eventsByDay: Events.byDay(window.day); calendars: window.colors; todayKey: "2026-12-24"; dateLocale: Qt.locale("en_GB"); foreground: window.ink; fontFamily: "monospace" }
    }
    App.EventsToolTip { id: tip; texts: words; events: window.day; calendars: window.colors; dayKey: "2026-12-24"; visible: true; x: 1330; y: 500 }
  }
  Timer {
    id: step; interval: 600; running: true
    onTriggered: {
      form.startNew("2026-12-29", 10)
      var field = window.guests(form)
      field.text = "maric"; field.cursorPosition = 5; field.textEdited(); field.pick(0)
      console.log("GUESTS", JSON.stringify(form.values().guests), "AGENDA", agenda.rows.length)
      form.calendarId = "p"; form.setAllDay(true)
      console.log("GOOGLE", form.googleGuests, JSON.stringify(form.values().reminders), JSON.stringify(form.reminders))
      field.text = "petr"; field.cursorPosition = 4; field.textEdited()
      shot.start()
    }
  }
  Timer { id: shot; interval: 500; onTriggered: page.grabToImage(function(result) { result.saveToFile("screens.png"); console.log("DONE"); Qt.quit() }) }
}
