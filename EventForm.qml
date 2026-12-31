import QtQuick
import QtQuick.Controls as Controls
import "kit"
import "Events.js" as Events

// One event, new or existing. An event that cannot be changed shows the
// same form with everything locked.
Column {
  id: form

  property var texts
  property var calendars: []      // the ones that can be written to
  property var allCalendars: []
  property var people: []        // {name, email} for the guests field
  property color foreground
  property string fontFamily
  property var dateLocale: Qt.locale()
  property int weekStart: 1
  property string dateFormat: Qt.locale().dateFormat(Locale.ShortFormat)  // the region's, whatever the language
  readonly property var dateStyle: Events.dateStyle(dateFormat)
  function showDate(day) { return Events.showDate(day, dateStyle) }
  function readDate(text) { return Events.parseDate(text, dateStyle) }
  property var timeStyle: Events.systemTime()
  function showTime(time) { return Events.showTime(time, timeStyle) }
  function readTime(text) { return Events.parseTime(text, timeStyle) }
  property bool busy: false
  property string error: ""
  property bool confirming: false
  // The change waiting for a yes, because guests will get mail about it.
  property var waiting: null
  readonly property var calendar: allCalendars.filter(function(c) { return c.id === calendarId })[0] || ({ name: "", canInvite: false })
  readonly property var oldGuests: original !== null && original.guests ? original.guests.map(function(g) { return g.email }) : []

  // What the event was when the form opened; null while making a new one.
  property var original: null
  property string calendarId: ""
  property bool allDay: false
  property bool showAs: true
  property bool secret: false
  property string rule: ""
  property var reminders: []
  readonly property bool googleGuests: calendar.kind === "google" && calendar.canInvite === true && guestsField.text.trim() !== ""
  readonly property var keptReminders: googleGuests ? Events.googleReminders(reminders) : reminders
  property int length: 60         // minutes, or days less one for whole days

  readonly property bool existing: original !== null
  readonly property bool locked: existing && original.locked !== ""
  readonly property bool timesLocked: locked || (existing && original.timesLocked)

  signal saved(string calendar, string uid, var fields)
  signal deleted(string calendar, string uid, bool notify)
  signal answered(string calendar, string uid, string answer)
  signal joined(string url)
  signal closed()

  spacing: Theme.space(10)

  function startNew(day, hour) {
    confirming = false
    original = null
    var preferred = calendars.filter(function(c) { return c.isDefault })[0] || calendars[0]
    calendarId = preferred ? preferred.id : ""
    fill({ title: "", location: "", url: "", description: "", allDay: false, rrule: "", busy: true, private: false,
      reminders: [15], start: day + "T" + Events.two(hour) + ":00", end: "" })
    var end = Events.fromMinutes(Events.minutes(day, Events.two(hour) + ":00") + 60)
    endDay.text = showDate(end.day)
    endTime.text = showTime(end.time)
    length = 60
    titleField.forceActiveFocus()
  }

  function startEdit(event) {
    original = event
    calendarId = event.calendar
    fill(event)
    form.forceActiveFocus()
  }

  function fill(event) {
    error = ""
    confirming = false
    waiting = null
    guestsField.found = []
    guestsField.text = (event.guests || []).map(function(g) { return g.email }).join(", ")
    guestsField.done = guestsField.text
    titleField.text = event.title
    locationField.text = event.location
    linkField.text = event.url
    notes.text = event.description
    allDay = event.allDay
    showAs = event.busy
    secret = event.private
    reminders = event.reminders.slice()
    var parts = Events.splitRule(event.rrule)
    rule = parts.rule
    untilField.text = showDate(parts.until)
    startDay.text = showDate(event.start.slice(0, 10))
    startTime.text = showTime(event.allDay ? "09:00" : event.start.slice(11, 16))
    endDay.text = showDate(event.end.slice(0, 10))
    endTime.text = showTime(event.allDay ? "10:00" : event.end.slice(11, 16))
    rememberLength()
  }

  function moment(dayField, timeField) {
    var day = form.readDate(dayField.text), time = allDay ? "00:00" : form.readTime(timeField.text)
    return day === "" || time === "" ? NaN : Events.minutes(day, time)
  }

  function rememberLength() {
    var value = moment(endDay, endTime) - moment(startDay, startTime)
    if (value >= 0) length = value
  }

  // Moving the start takes the end along, so the length stays.
  function startMoved() {
    var start = moment(startDay, startTime)
    if (isNaN(start)) return
    var end = Events.fromMinutes(start + length)
    endDay.text = showDate(end.day)
    if (!allDay) endTime.text = showTime(end.time)
  }

  function setAllDay(on) {
    allDay = on
    reminders = on ? [-540] : [15]
    rememberLength()
    if (moment(endDay, endTime) < moment(startDay, startTime)) { length = on ? 0 : 60; startMoved() }
  }

  function toggleReminder(minutes) {
    var list = keptReminders.filter(function(m) { return m !== minutes })
    if (list.length === keptReminders.length) list.push(minutes)
    reminders = list.sort(function(a, b) { return a - b })
  }

  function reminderLabel(minutes) {
    var number = Theme.number
    if (allDay) {
      var days = Math.ceil(minutes / 1440), clock = days * 1440 - minutes
      var time = showTime(Events.two(Math.floor(clock / 60)) + ":" + Events.two(clock % 60))
      if (days <= 0) return texts.t("remind.sameDay").arg(time)
      return days === 1 ? texts.t("remind.dayBefore").arg(time) : texts.t("remind.daysBefore").arg(number(days)).arg(time)
    }
    if (minutes === 0) return texts.t("remind.start")
    if (minutes % 1440 === 0) return texts.t("remind.days").arg(number(minutes / 1440))
    return minutes % 60 === 0 ? texts.t("remind.hours").arg(number(minutes / 60)) : texts.t("remind.short").arg(number(minutes))
  }

  function values() {
    var from = form.readDate(startDay.text), to = form.readDate(endDay.text)
    var fromTime = form.readTime(startTime.text), toTime = form.readTime(endTime.text)
    if (from === "" || to === "" || (!allDay && (fromTime === "" || toTime === ""))) { error = "bad-time"; return null }
    var guests = calendar.canInvite ? Events.parseGuests(guestsField.text) : oldGuests
    if (guests === null) { error = "bad-guest"; return null }
    var until = form.readDate(untilField.text)
    if (rule !== "" && untilField.text.trim() !== "" && (until === "" || until < from)) { error = "bad-repeat"; return null }
    return {
      title: titleField.text.trim(), location: locationField.text.trim(), url: linkField.text.trim(),
      description: notes.text.trim(), allDay: allDay,
      start: allDay ? from : from + "T" + fromTime, end: allDay ? to : to + "T" + toTime,
      rrule: Events.joinRule(rule, until), busy: showAs, private: secret, reminders: keptReminders, guests: guests
    }
  }

  function save() {
    if (locked || busy || calendarId === "" || waiting !== null || confirming) return
    error = ""
    var now = values()
    if (now === null) return
    if (now.title === "") { error = "no-title"; return }
    if (now.end < now.start) { error = "end-before-start"; return }
    if (!existing) { send("", now, now.guests.length); return }
    var before = {}
    for (var key in now) before[key] = typeof original[key] === "string" ? original[key].trim() : original[key]
    before.guests = oldGuests
    before.rrule = Events.joinRule(Events.splitRule(original.rrule).rule, Events.splitRule(original.rrule).until)
    var difference = Events.changed(before, now)
    if (Object.keys(difference).length === 0) closed()
    else {
      // Whoever was removed hears about it too.
      var everyone = {}
      oldGuests.concat(now.guests).forEach(function(guest) { everyone[guest.toLowerCase()] = true })
      send(original.uid, difference, Object.keys(everyone).length)
    }
  }

  function send(uid, fields, guests) {
    if (guests > 0) waiting = { uid: uid, fields: fields, guests: guests }
    else saved(calendarId, uid, fields)
  }

  function confirmed() {
    if (busy) return
    if (confirming) { deleted(calendarId, original.uid, oldGuests.length > 0); return }
    var change = waiting
    waiting = null
    change.fields.notify = true
    saved(calendarId, change.uid, change.fields)
  }

  Keys.onPressed: function(event) {
    if (event.key === Qt.Key_Escape) {
      if (waiting !== null) waiting = null
      else if (confirming) confirming = false
      else closed()
      event.accepted = true
    } else if ((event.key === Qt.Key_Return || event.key === Qt.Key_Enter) && (event.modifiers & Qt.ControlModifier)) {
      save()
      event.accepted = true
    }
  }

  component Label: Text {
    width: Theme.space(90)
    height: Theme.controlHeight
    verticalAlignment: Text.AlignVCenter
    textFormat: Text.PlainText
    color: Theme.faint(form.foreground, 1.5)
    font.family: form.fontFamily
    font.pixelSize: Theme.bodySmall
  }

  component Field: TextField {
    foreground: form.foreground
    font.family: form.fontFamily
    readOnly: form.locked
    onAccepted: form.save()
  }

  // A field with something to pick from below it while it has the keyboard. Typing stays possible,
  // and the arrow keys go one step on or back.
  component Helped: Field {
    id: helped
    property bool dismissed: false
    default property alias help: popup.contentItem
    signal stepped(int by)
    onActiveFocusChanged: dismissed = false
    onPressed: dismissed = false
    Keys.priority: Keys.BeforeItem
    Keys.onPressed: function(event) {
      if (readOnly) return
      if (event.key === Qt.Key_Up || event.key === Qt.Key_Down) stepped(event.key === Qt.Key_Up ? 1 : -1)
      else if (event.key === Qt.Key_Escape && popup.visible) dismissed = true
      else return
      event.accepted = true
    }
    Controls.Popup {
      id: popup
      y: helped.height + Theme.space(4)
      margins: Theme.space(4)
      padding: Theme.space(8)
      focus: false
      closePolicy: Controls.Popup.CloseOnPressOutsideParent  // a press beside it closes it, one in the field does not
      onClosed: helped.dismissed = true
      visible: helped.activeFocus && !helped.readOnly && !helped.dismissed && form.visible
      background: Rectangle { radius: Theme.cornerRadius; color: Theme.background; border.width: 1; border.color: Qt.alpha(form.foreground, 0.3) }
    }
  }
  component DateField: Helped {
    id: dateField
    signal moved()
    function set(day) { text = form.showDate(day); moved() }
    width: Theme.space(120)
    readOnly: form.timesLocked
    onEditingFinished: { var d = form.readDate(text); if (d !== "") set(d) }
    onStepped: function(by) { var d = form.readDate(text); if (d !== "") set(Events.stepDate(d, by)) }
    DateHelp {
      value: form.readDate(dateField.text)
      weekStart: form.weekStart
      dateLocale: form.dateLocale
      foreground: form.foreground
      fontFamily: form.fontFamily
      onPicked: function(day) { dateField.set(day); dateField.dismissed = true }
    }
  }
  component TimeField: Helped {
    id: timeField
    property string after: ""  // the start, when this is the end on the same day
    signal moved()
    function set(time) { text = form.showTime(time); moved() }
    visible: !form.allDay
    width: Theme.space(form.timeStyle.twelve ? 96 : 70)
    readOnly: form.timesLocked
    onEditingFinished: { var t = form.readTime(text); if (t !== "") set(t) }
    onStepped: function(by) { var t = form.readTime(text); if (t !== "") set(Events.stepTime(t, by)) }
    TimeHelp {
      implicitWidth: Theme.space(form.timeStyle.twelve ? 180 : 150)
      value: form.readTime(timeField.text)
      choices: Events.timeChoices(timeField.after).map(function(c) { return { time: c.time, label: form.showTime(c.time), note: c.length ? form.lengthLabel(c.length) : "" } })
      foreground: form.foreground
      fontFamily: form.fontFamily
      onPicked: function(time) { timeField.set(time); timeField.dismissed = true }
    }
  }

  function lengthLabel(minutes) {
    return minutes < 60 ? texts.t("remind.minutes").arg(Theme.number(minutes)) : texts.t("remind.hours").arg(Theme.number(minutes / 60))
  }

  component Line: Row {
    width: form.width
    spacing: Theme.space(10)
  }

  readonly property real fieldWidth: width - Theme.space(100)

  Field {
    id: titleField
    width: parent.width
    placeholderText: form.texts.t("title")
    font.pixelSize: Theme.subtitle
    maximumLength: 500
  }

  Line {
    Label { text: form.texts.t("calendar") }
    Dropdown {
      id: calendarChoice
      visible: !form.existing
      width: form.fieldWidth
      showLabel: false
      value: form.calendarId
      options: form.calendars.map(function(c) { return { value: c.id, label: c.name } })
      foreground: form.foreground
      fontFamily: form.fontFamily
      // A choice overwrites the binding, and the next event would show it still.
      onChanged: function(value) { form.calendarId = value; calendarChoice.value = Qt.binding(function() { return form.calendarId }) }
    }
    Label {
      visible: form.existing
      width: form.fieldWidth
      elide: Text.ElideRight
      color: form.foreground
      text: form.calendar.name
    }
  }

  Line {
    Label { text: form.texts.t("starts") }
    DateField {
      id: startDay
      onMoved: form.startMoved()
    }
    TimeField {
      id: startTime
      onMoved: form.startMoved()
    }
    GreenSwitch {
      anchors.verticalCenter: parent.verticalCenter
      checked: form.allDay
      interactive: !form.timesLocked
      foreground: form.foreground
      onToggled: form.setAllDay(!form.allDay)
    }
    Label { width: implicitWidth; text: form.texts.t("allDay") }
  }

  Line {
    Label { text: form.texts.t("ends") }
    DateField {
      id: endDay
      onMoved: form.rememberLength()
    }
    TimeField {
      id: endTime
      after: endDay.text === startDay.text ? form.readTime(startTime.text) : ""
      onMoved: form.rememberLength()
    }
  }

  Line {
    Label { text: form.texts.t("repeat") }
    Dropdown {
      id: repeatChoice
      width: Theme.space(170)
      enabled: !form.timesLocked
      showLabel: false
      value: form.rule
      options: {
        var names = ["never", "daily", "weekly", "biweekly", "monthly", "yearly"]
        var list = Events.REPEATS.map(function(rule, i) { return { value: rule, label: form.texts.t("repeat." + names[i]) } })
        if (Events.REPEATS.indexOf(form.rule) < 0) list.push({ value: form.rule, label: form.texts.t("repeat.custom") })
        return list
      }
      foreground: form.foreground
      fontFamily: form.fontFamily
      onChanged: function(value) { form.rule = value; repeatChoice.value = Qt.binding(function() { return form.rule }) }
    }
    Label { visible: form.rule !== ""; width: implicitWidth; text: form.texts.t("until") }
    DateField {
      id: untilField
      visible: form.rule !== ""
      placeholderText: form.texts.t("untilHint")
    }
  }

  Line {
    Label { text: form.texts.t("location") }
    Field { id: locationField; width: form.fieldWidth; maximumLength: 1000 }
  }

  Line {
    visible: form.calendar.canInvite || form.oldGuests.length > 0
    Label { text: form.texts.t("guests") }
    Column {
      width: form.fieldWidth
      spacing: Theme.space(4)
      Field {
        id: guestsField
        width: parent.width
        readOnly: form.timesLocked || !form.calendar.canInvite
        placeholderText: form.texts.t("guestsHint")

        property var found: []
        property int at: 0
        function pick(index) {
          var next = Events.pickGuest(text, cursorPosition, found[index].email)
          found = []
          text = next.text
          cursorPosition = next.cursor
          done = next.cursor === next.text.length ? next.text : ""
          forceActiveFocus()
        }
        property string done: ""  // the guests that are complete
        onTextEdited: {
          at = 0
          var next = cursorPosition === text.length ? Events.continueGuests(done, text) : text
          if (next !== text) { text = next; cursorPosition = next.length }
          found = Events.suggestGuests(form.people, text, cursorPosition, 5)
        }
        onReadOnlyChanged: found = []
        Keys.priority: Keys.BeforeItem
        Keys.onPressed: function(event) {
          if (found.length === 0 || (event.modifiers & Qt.ControlModifier)) return
          if (event.key === Qt.Key_Down) at = (at + 1) % found.length
          else if (event.key === Qt.Key_Up) at = (at + found.length - 1) % found.length
          else if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter || event.key === Qt.Key_Tab) pick(at)
          else if (event.key === Qt.Key_Escape) found = []
          else return
          event.accepted = true
        }
      }
      Column {
        width: parent.width
        visible: guestsField.found.length > 0

        Repeater {
          model: guestsField.found

          Rectangle {
            id: suggestion
            required property var modelData
            required property int index
            width: parent.width
            height: who.implicitHeight + Theme.space(10)
            radius: Theme.cornerRadius
            color: index === guestsField.at ? Theme.hoverFill(form.foreground) : "transparent"

            Text {
              id: who
              anchors.left: parent.left
              anchors.right: parent.right
              anchors.margins: Theme.space(10)
              anchors.verticalCenter: parent.verticalCenter
              textFormat: Text.PlainText
              elide: Text.ElideRight
              text: suggestion.modelData.name === "" ? suggestion.modelData.email : suggestion.modelData.name + "  ·  " + suggestion.modelData.email
              color: form.foreground
              font.family: form.fontFamily
              font.pixelSize: Theme.bodySmall
            }
            MouseArea {
              anchors.fill: parent
              hoverEnabled: true
              cursorShape: Qt.PointingHandCursor
              onEntered: guestsField.at = suggestion.index
              onClicked: guestsField.pick(suggestion.index)
            }
          }
        }
      }
      Text {
        width: parent.width
        visible: text !== ""
        textFormat: Text.PlainText
        wrapMode: Text.Wrap
        maximumLineCount: 4
        elide: Text.ElideRight
        text: {
          if (form.original === null || !form.oldGuests.length) return ""
          var parts = form.original.guests.map(function(g) { return g.email + ": " + form.texts.t("answer." + g.answer, g.answer.toLowerCase()) })
          if (form.original.locked === "invited" && form.original.organizer) parts.unshift(form.texts.t("invitedBy").arg(form.original.organizer))
          return parts.join("  ·  ")
        }
        color: Theme.faint(form.foreground, 1.5)
        font.family: form.fontFamily
        font.pixelSize: Theme.caption
      }
    }
  }

  Line {
    visible: form.existing && (form.original.answer || "") !== ""
    Label { text: "" }
    Row {
      spacing: Theme.space(6)
      Repeater {
        model: [["ACCEPTED", "accept"], ["TENTATIVE", "maybe"], ["DECLINED", "decline"]]
        Button {
          required property var modelData
          text: form.texts.t(modelData[1])
          selected: form.existing && form.original.answer === modelData[0]
          enabled: !form.busy
          bordered: true
          foreground: form.foreground
          fontFamily: form.fontFamily
          onClicked: if (!selected && !form.busy) form.answered(form.calendarId, form.original.uid, modelData[0])
        }
      }
    }
  }

  Line {
    visible: form.existing && (form.original.join || "") !== ""
    Label { text: "" }
    Button {
      text: form.existing && form.original.join ? form.texts.t("join") + "  ·  " + Events.hostOf(form.original.join) : ""
      bordered: true
      foreground: form.foreground
      fontFamily: form.fontFamily
      onClicked: form.joined(form.original.join)
    }
  }

  Line {
    Label { text: form.texts.t("link") }
    Field { id: linkField; width: form.fieldWidth; maximumLength: 2000; placeholderText: "https://" }
  }

  Line {
    Label { text: form.texts.t("notes") }
    Frame {
      width: form.fieldWidth
      height: Theme.space(76)
      focused: notes.activeFocus
      foreground: form.foreground

      Controls.ScrollView {
        anchors.fill: parent
        anchors.margins: Theme.space(2)

        Controls.TextArea {
          id: notes
          textFormat: TextEdit.PlainText
          wrapMode: TextEdit.Wrap
          readOnly: form.locked
          color: form.foreground
          selectionColor: Theme.selectionFill(form.foreground)
          selectedTextColor: form.foreground
          font.family: form.fontFamily
          font.pixelSize: Theme.body
          background: null
          KeyNavigation.priority: KeyNavigation.BeforeItem
          KeyNavigation.tab: titleField
        }
      }
    }
  }

  Line {
    Label { text: form.texts.t("reminders") }
    Flow {
      width: form.fieldWidth
      spacing: Theme.space(3)  // all of them in one row, in every language
      Repeater {
        model: Events.reminderChoices(form.allDay, form.keptReminders).filter(function(m) { return !form.googleGuests || m >= 0 })
        Button {
          required property int modelData
          text: form.reminderLabel(modelData)
          selected: form.keptReminders.indexOf(modelData) >= 0
          enabled: !form.locked && (selected || !form.googleGuests || form.keptReminders.length < 5)
          bordered: true
          fontSize: Theme.bodySmall
          foreground: form.foreground
          fontFamily: form.fontFamily
          onClicked: form.toggleReminder(modelData)
        }
      }
      Text {
        width: parent.width
        visible: !form.locked && form.keptReminders.length < form.reminders.length
        textFormat: Text.PlainText
        wrapMode: Text.Wrap
        text: form.texts.t("error.google-reminder")
        color: Theme.faint(form.foreground, 1.5)
        font.family: form.fontFamily
        font.pixelSize: Theme.caption
      }
    }
  }

  Line {
    Label { text: "" }
    GreenSwitch {
      anchors.verticalCenter: parent.verticalCenter
      checked: form.showAs
      interactive: !form.locked
      foreground: form.foreground
      onToggled: form.showAs = !form.showAs
    }
    Label { width: Math.max(Theme.space(70), implicitWidth); text: form.texts.t("busy") }
    GreenSwitch {
      anchors.verticalCenter: parent.verticalCenter
      checked: form.secret
      interactive: !form.locked
      foreground: form.foreground
      onToggled: form.secret = !form.secret
    }
    Label { width: implicitWidth; text: form.texts.t("private") }
  }

  Text {
    readonly property string code: form.error !== "" ? form.error : form.locked ? form.original.locked
      : form.timesLocked ? "has-exceptions" : ""
    width: parent.width
    visible: text !== ""
    textFormat: Text.PlainText
    wrapMode: Text.Wrap
    text: form.waiting !== null ? form.texts.tn("askInvite", form.waiting.guests).arg(Theme.number(form.waiting.guests))
      : form.confirming ? form.texts.t(form.original.rrule !== "" || form.original.timesLocked ? "deleteSeries" : "deleteAsk")
        + (form.oldGuests.length > 0 ? " " + form.texts.tn("askInvite", form.oldGuests.length).arg(Theme.number(form.oldGuests.length)) : "")
      : code !== "" ? form.texts.t("error." + code)
      : form.existing && form.original.rrule !== "" ? form.texts.t("seriesNote") : ""
    color: form.waiting !== null || form.confirming || form.error !== "" ? Theme.urgent : Theme.faint(form.foreground, 1.4)
    font.family: form.fontFamily
    font.pixelSize: Theme.bodySmall
  }

  Item {
    width: parent.width
    height: buttons.height

    Button {
      visible: form.existing && !form.locked && !form.confirming && form.waiting === null
      text: form.texts.t("delete")
      enabled: !form.busy
      foreground: Theme.urgent
      fontFamily: form.fontFamily
      onClicked: form.confirming = true
    }

    Row {
      id: buttons
      anchors.right: parent.right
      spacing: Theme.space(8)

      Button {
        text: form.texts.t(form.locked ? "close" : form.waiting !== null ? "dontSend" : "cancel")
        foreground: form.foreground
        fontFamily: form.fontFamily
        onClicked: { if (form.waiting !== null) form.waiting = null; else if (form.confirming) form.confirming = false; else form.closed() }
      }
      Button {
        visible: !form.locked
        text: form.busy ? form.texts.t("saving") : form.texts.t(form.waiting !== null ? "send" : form.confirming ? "delete" : "save")
        enabled: !form.busy
        bordered: true
        foreground: form.confirming ? Theme.urgent : form.foreground
        fontFamily: form.fontFamily
        onClicked: {
          if (form.confirming || form.waiting !== null) form.confirmed()
          else form.save()
        }
      }
    }
  }
}
