// Picking guests from the address book; run with node.
const assert = require("assert"), fs = require("fs")
const code = fs.readFileSync(__dirname + "/../Events.js", "utf8").replace(".pragma library", "")
const { timeStyle, showTime, parseTime, timeLabel, dateStyle, showDate, parseDate, timeChoices, stepDate, stepTime, suggestGuests, continueGuests, pickGuest, parseGuests } = new Function(code + "; return { timeStyle, showTime, parseTime, timeLabel, dateStyle, showDate, parseDate, timeChoices, stepDate, stepTime, suggestGuests, continueGuests, pickGuest, parseGuests }")()
const people = [{ name: "Ana Marić", email: "ana.m@x.cz" }, { name: "Đuro Novak", email: "dn@x.cz" }, { name: "", email: "info@ana.cz" }]
const s = (text, cursor = text.length) => suggestGuests(people, text, cursor, 5).map(p => p.email)
assert.deepStrictEqual(s("maric"), ["ana.m@x.cz"]); assert.deepStrictEqual(s("ana"), ["ana.m@x.cz", "info@ana.cz"]); assert.deepStrictEqual(s("ma an"), ["ana.m@x.cz"])
assert.deepStrictEqual(s("duro"), ["dn@x.cz"]); assert.deepStrictEqual(s("a"), []); assert.deepStrictEqual(s("arić"), []); assert.deepStrictEqual(s(""), [])
assert.deepStrictEqual(s("ana.m@x.cz, ana"), ["info@ana.cz"]); assert.deepStrictEqual(s("ana.m@x.cz"), []); assert.deepStrictEqual(s("ana, dn@x.cz", 3), ["ana.m@x.cz", "info@ana.cz"])
assert.deepStrictEqual(pickGuest("a@b.cz,mar", 10, "ana.m@x.cz"), { text: "a@b.cz, ana.m@x.cz", cursor: 18 })
assert.deepStrictEqual(pickGuest("mar, dn@x.cz", 3, "ana.m@x.cz"), { text: "ana.m@x.cz, dn@x.cz", cursor: 10 })
assert.deepStrictEqual(parseGuests(pickGuest("mar", 3, "ana.m@x.cz").text), ["ana.m@x.cz"])
// Dates and times
assert.strictEqual(timeChoices("").length, 48); assert.deepStrictEqual(timeChoices("09:00").slice(0, 5).map(c => c.time + " " + c.length), ["09:15 15", "09:30 30", "09:45 45", "10:00 60", "10:30 90"]); assert.deepStrictEqual(timeChoices("23:50"), [])
assert.deepStrictEqual([stepDate("2026-12-31", 1), stepDate("2027-03-01", -1)], ["2027-01-01", "2027-02-28"]); assert.deepStrictEqual([stepTime("09:00", 1), stepTime("09:10", 1), stepTime("09:10", -1), stepTime("00:00", -1), stepTime("23:50", 1)], ["09:15", "09:15", "09:00", "00:00", "23:45"])
assert.deepStrictEqual(pickGuest("mar", 3, "ana.m@x.cz"), { text: "ana.m@x.cz", cursor: 10 })
for (const [done, typed, now] of [["a@b.cz", "a@b.czp", "a@b.cz, p"], ["a@b.cz", "a@b.cz ", "a@b.cz, "], ["a@b.cz", "a@b.cz,", "a@b.cz,"], ["a@b.cz", "a@b.cz; p", "a@b.cz; p"], ["a@b.cz", "a@b.c", "a@b.c"], ["", "a@b.cz ", "a@b.cz, "], ["a@b.cz", "a@b.cz, c@d.cz ", "a@b.cz, c@d.cz, "], ["", "ana m", "ana m"], ["", "ana ", "ana "], ["", "a@b.cz, c@d.cz ", "a@b.cz, c@d.cz, "]]) assert.strictEqual(continueGuests(done, typed), now)
// Times the way the region writes them
for (const [format, am, pm, evening, morning] of [["HH:mm", "AM", "PM", "18:05", "09:00"], ["h:mm Ap", "AM", "PM", "6:05 PM", "9:00 AM"], ["Ap h:mm", "오전", "오후", "오후 6:05", "오전 9:00"], ["h:mm Ap", "a.m.", "p.m.", "6:05 p.m.", "9:00 a.m."], ["H.mm", "ap.", "ip.", "18.05", "9.00"], ["", "", "", "18:05", "09:00"]]) {
  const style = timeStyle(format, am, pm); assert.deepStrictEqual([showTime("18:05", style), showTime("09:00", style)], [evening, morning])
  for (let h = 0; h < 24; h++) { const t = String(h).padStart(2, "0") + ":30"; assert.strictEqual(parseTime(showTime(t, style), style), t) }
  for (const [typed, time] of [["9", "09:00"], ["930", "09:30"], ["18:05", "18:05"], ["6 pm", "18:00"], ["12am", "00:00"], ["12 PM", "12:00"], ["13 pm", ""], ["x", ""], ["25", ""]]) assert.strictEqual(parseTime(typed, style), time, format + " " + typed)
}
assert.strictEqual(timeLabel({ firstDay: "2026-12-24", lastDay: "2026-12-24", startTime: "09:00", endTime: "18:05" }, "2026-12-24", "", timeStyle("h:mm Ap", "AM", "PM")), "9:00 AM – 6:05 PM")
// Dates the way the region writes them
for (const [format, text] of [["dd. MM. yyyy.", "31.12.2026."], ["M/d/yy", "12/31/2026"], ["dd/MM/yyyy", "31/12/2026"], ["dd.MM.yy", "31.12.2026"], ["dd-MM-yyyy", "31-12-2026"], ["yyyy/M/d", "2026/12/31"], ["d\u200f/M\u200f/yyyy", "31/12/2026"], ["d.MM.yy 'г'.", "31.12.2026."], ["", "2026-12-31"], ["ddd yy", "2026-12-31"]]) {
  const style = dateStyle(format); assert.strictEqual(showDate("2026-12-31", style), text)
  for (const typed of [text, "2026-12-31", "31.12.2026", "31. 12. 2026."]) assert.strictEqual(parseDate(typed, style), "2026-12-31", format + " " + typed)
}
assert.deepStrictEqual([parseDate("4/3/2026", dateStyle("M/d/yy")), parseDate("4/3/2026", dateStyle("dd/MM/yyyy")), parseDate("31/12/2026", dateStyle("M/d/yy")), parseDate("29.2.2026", dateStyle("dd.MM.yy")), parseDate("1.2.26"), showDate("", dateStyle(""))], ["2026-04-03", "2026-03-04", "", "", "", ""])
console.log("OK")
