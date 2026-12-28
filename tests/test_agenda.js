// The agenda's rows; run with node.
const assert = require("assert"), fs = require("fs")
const code = fs.readFileSync(__dirname + "/../Events.js", "utf8").replace(".pragma library", "")
const { agenda, byDay, googleReminders } = new Function(code + "; return { agenda, byDay, googleReminders }")()
const e = (title, firstDay, lastDay, startTime, endTime) => ({ title, firstDay, lastDay, startTime, endTime, allDay: startTime === "" })
const days = byDay([e("prosao", "2026-12-30", "2026-12-30", "08:00", "09:00"), e("traje", "2026-12-30", "2026-12-30", "09:30", "11:00"), e("praznik", "2026-12-30", "2026-12-30", "", ""),
  e("put", "2026-12-29", "2027-01-01", "20:00", "07:00"), e("jucer", "2026-12-29", "2026-12-29", "10:00", "11:00"), e("kasnije", "2027-01-05", "2027-01-05", "10:00", "11:00")])
const show = n => agenda(days, "2026-12-30", n, "10:00").map(d => [d.day, d.events.map(x => x.event.title + (x.over ? "*" : ""))])
assert.deepStrictEqual(show(1), [["2026-12-30", ["praznik", "put", "prosao*", "traje"]]])
assert.deepStrictEqual(show(7).map(d => d[0]), ["2026-12-30", "2026-12-31", "2027-01-01", "2027-01-05"])
assert.deepStrictEqual(show(6).map(d => d[0]), ["2026-12-30", "2026-12-31", "2027-01-01"])
assert.deepStrictEqual(agenda({}, "2026-12-30", 30, "10:00"), [])
// What Google takes with guests
assert.deepStrictEqual(googleReminders([-540]), []); assert.deepStrictEqual(googleReminders([1440, 0, 5, 15, 30, 60]), [0, 5, 15, 30, 60]); assert.deepStrictEqual(googleReminders([900, 50000, -540]), [900])
console.log("OK")
