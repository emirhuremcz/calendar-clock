.pragma library

// Events for the month grid. Days are "yyyy-mm-dd" keys throughout, the
// same as Model.dateKey, so nothing here depends on a time zone.

function nextDay(key) {
  var p = key.split("-")
  return new Date(Date.UTC(Number(p[0]), Number(p[1]) - 1, Number(p[2]) + 1)).toISOString().slice(0, 10)
}

// An event of several days is listed under each of them.
function byDay(events) {
  var days = {}
  for (var i = 0; i < events.length; i++) {
    var key = events[i].firstDay
    for (var n = 0; key <= events[i].lastDay && n < 400; n++) {
      if (!days[key]) days[key] = []
      days[key].push(events[i])
      key = nextDay(key)
    }
  }
  for (var day in days) days[day].sort(function(a, b) { return order(a, day) - order(b, day) })
  return days
}

function withoutEvent(days, calendar, uid) {
  var result = {}
  for (var day in days) result[day] = days[day].filter(function(e) { return e.calendar !== calendar || e.uid !== uid })
  return result
}

// Whole days first, then by the time it starts on that day.
function order(event, day) {
  if (event.allDay) return -2
  if (event.firstDay < day) return -1
  return Number(event.startTime.replace(":", ""))
}

// The days from today on that have something: [{day, events: [{event, over}]}].
// What ended by now, "HH:MM", is over; a whole day lasts until midnight.
function agenda(days, today, count, now) {
  var result = [], key = today
  for (var n = 0; n < count; n++, key = nextDay(key)) {
    if (!(days[key] || []).length) continue
    result.push({ day: key, events: days[key].map(function(e) {
      return { event: e, over: key === today && !e.allDay && e.lastDay === key && e.endTime <= now }
    }) })
  }
  return result
}

function dotColors(events, calendars, limit) {
  var seen = {}, colors = []
  for (var i = 0; i < events.length && colors.length < limit; i++) {
    var id = events[i].calendar
    if (seen[id] || !calendars[id]) continue
    seen[id] = true
    colors.push(calendars[id].color)
  }
  return colors
}

// "09:00 – 10:30", with an arrow where the event runs past this day.
function timeLabel(event, day, allDay) {
  if (event.allDay) return allDay
  var start = event.firstDay < day ? "…" : event.startTime
  var end = event.lastDay > day ? "…" : event.endTime
  return start === end ? start : start + " – " + end
}

// Descriptions can be HTML and very long; the tooltip shows a few plain words.
function shortText(value, limit) {
  var plain = String(value).replace(/<[^>]*>/g, " ").replace(/&nbsp;/g, " ").replace(/&amp;/g, "&")
    .replace(/\s+/g, " ").trim()
  return plain.length > limit ? plain.slice(0, limit - 1).trim() + "…" : plain
}

// ---- The form

// "9", "930", "9.30" and "9:30" all mean 09:30 or 09:00; "" when it is no time.
function parseTime(value) {
  var m = /^\s*(\d{1,2})(?:[:.\s]?(\d{2}))?\s*$/.exec(String(value))
  if (!m) return ""
  var h = Number(m[1]), min = Number(m[2] || 0)
  return h < 24 && min < 60 ? two(h) + ":" + two(min) : ""
}

// yyyy-mm-dd, or day first as in 24.12.2026; "" when there is no such day.
function parseDate(value) {
  var text = String(value).trim(), m = /^(\d{4})-(\d{1,2})-(\d{1,2})$/.exec(text), y, mo, d
  if (m) { y = m[1]; mo = m[2]; d = m[3] }
  else if ((m = /^(\d{1,2})[.\/]\s*(\d{1,2})[.\/]\s*(\d{4})\.?$/.exec(text))) { y = m[3]; mo = m[2]; d = m[1] }
  else return ""
  var date = new Date(Date.UTC(Number(y), Number(mo) - 1, Number(d)))
  if (Number(y) < 1900 || date.getUTCMonth() !== Number(mo) - 1) return ""
  return date.toISOString().slice(0, 10)
}

function two(n) { return (n < 10 ? "0" : "") + n }

// Minutes on a clock without time zones, for keeping an event's length.
function minutes(day, time) {
  var p = day.split("-"), t = (time || "00:00").split(":")
  return Date.UTC(Number(p[0]), Number(p[1]) - 1, Number(p[2]), Number(t[0]), Number(t[1])) / 60000
}

function fromMinutes(value) {
  var iso = new Date(value * 60000).toISOString()
  return { day: iso.slice(0, 10), time: iso.slice(11, 16) }
}

// Half hours of a day; after a start on the same day, what follows it with its length in minutes.
function timeChoices(after) {
  var list = [], from = after === "" ? 0 : Number(after.slice(0, 2)) * 60 + Number(after.slice(3))
  if (after === "") for (var t = 0; t < 1440; t += 30) list.push({ time: two(Math.floor(t / 60)) + ":" + two(t % 60), length: 0 })
  else for (var n = 15; from + n < 1440; n += n < 60 ? 15 : 30) list.push({ time: two(Math.floor((from + n) / 60)) + ":" + two((from + n) % 60), length: n })
  return list
}

// One day or a quarter of an hour further, for the arrow keys. A time stays within its day.
function stepDate(day, by) { return fromMinutes(minutes(day, "00:00") + by * 1440).day }
function stepTime(time, by) {
  var now = Number(time.slice(0, 2)) * 60 + Number(time.slice(3))
  var next = by > 0 ? (Math.floor(now / 15) + 1) * 15 : (Math.ceil(now / 15) - 1) * 15
  next = Math.max(0, Math.min(1425, next))
  return two(Math.floor(next / 60)) + ":" + two(next % 60)
}

var REPEATS = ["", "FREQ=DAILY", "FREQ=WEEKLY", "FREQ=WEEKLY;INTERVAL=2", "FREQ=MONTHLY", "FREQ=YEARLY"]

// A stored rule as the choice in the form and the last day it repeats on.
function splitRule(rule) {
  var m = /;?UNTIL=(\d{4})(\d{2})(\d{2})/.exec(rule)
  return { rule: rule.replace(/;?UNTIL=[^;]*/, "").replace(/;?INTERVAL=1(?=;|$)/, ""), until: m ? m[1] + "-" + m[2] + "-" + m[3] : "" }
}

function joinRule(rule, until) {
  return rule === "" || until === "" ? rule : rule.replace(/;?COUNT=\d+/, "") + ";UNTIL=" + until.replace(/-/g, "")
}

// Minutes before the start; on a whole day -540 is nine that morning.
function reminderChoices(allDay, chosen) {
  var list = allDay ? [-540, 900, 9540] : [0, 5, 15, 30, 60, 120, 1440]
  for (var i = 0; i < chosen.length; i++) if (list.indexOf(chosen[i]) < 0) list.push(chosen[i])
  return list.sort(function(a, b) { return a - b })
}

// Only what differs goes to edit.py, so the rest of the event stays as it was.
function changed(before, now) {
  var result = {}
  for (var key in now) if (JSON.stringify(now[key]) !== JSON.stringify(before[key])) result[key] = now[key]
  if ("start" in result || "end" in result || "allDay" in result) {
    result.start = now.start
    result.end = now.end
    result.allDay = now.allDay
  }
  return result
}

// Addresses typed with commas, semicolons or spaces between; null when one is wrong.
function parseGuests(value) {
  var list = [], seen = {}, parts = String(value).split(/[,;\s]+/)
  for (var i = 0; i < parts.length; i++) {
    if (parts[i] === "") continue
    if (!/^[^\s@<>,;:"\\()]+@[^\s@<>,;:"\\()]+\.[^\s@<>,;:"\\().]+$/.test(parts[i])) return null
    if (seen[parts[i].toLowerCase()]) continue
    seen[parts[i].toLowerCase()] = true
    list.push(parts[i])
  }
  return list
}

// ---- Guests from the address book

// Without accents, so "maric" finds Marić.
function plain(value) {
  return String(value).toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/đ/g, "d").replace(/ł/g, "l")
}

// Where the address being typed begins and ends, between the commas.
function guestAt(value, cursor) {
  var from = Math.max(value.lastIndexOf(",", cursor - 1), value.lastIndexOf(";", cursor - 1)) + 1
  if (cursor === 0) from = 0
  var rest = value.slice(cursor).search(/[,;]/)
  return { from: from, to: rest < 0 ? value.length : cursor + rest, words: plain(value.slice(from, cursor)).split(/\s+/).filter(function(w) { return w !== "" }) }
}

// Every word typed has to begin a word of the name or the address.
function suggestGuests(people, value, cursor, limit) {
  var at = guestAt(value, cursor), found = []
  if (at.words.join("").length < 2) return found
  var others = (value.slice(0, at.from) + "," + value.slice(at.to)).toLowerCase().split(/[,;\s]+/)
  for (var i = 0; i < people.length && found.length < limit; i++) {
    var mail = people[i].email.toLowerCase()
    if (others.indexOf(mail) >= 0) continue
    var parts = plain(people[i].name).split(/[\s.,()-]+/).concat(mail.split(/[@._-]+/), [mail])
    var fits = at.words.every(function(word) { return parts.some(function(part) { return part.indexOf(word) === 0 }) })
    if (fits && !(at.words.length === 1 && at.words[0] === mail)) found.push(people[i])
  }
  return found
}

function pickGuest(value, cursor, email) {
  var at = guestAt(value, cursor)
  var before = value.slice(0, at.from) + (at.from > 0 ? " " : "") + email + ", "
  return { text: before + value.slice(at.to).replace(/^[,;]\s*/, ""), cursor: before.length }
}
