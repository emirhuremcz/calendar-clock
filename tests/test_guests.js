// Picking guests from the address book; run with node.
const assert = require("assert"), fs = require("fs")
const code = fs.readFileSync(__dirname + "/../Events.js", "utf8").replace(".pragma library", "")
const { timeChoices, stepDate, stepTime, suggestGuests, pickGuest, parseGuests } = new Function(code + "; return { timeChoices, stepDate, stepTime, suggestGuests, pickGuest, parseGuests }")()
const people = [{ name: "Ana Marić", email: "ana.m@x.cz" }, { name: "Đuro Novak", email: "dn@x.cz" }, { name: "", email: "info@ana.cz" }]
const s = (text, cursor = text.length) => suggestGuests(people, text, cursor, 5).map(p => p.email)
assert.deepStrictEqual(s("maric"), ["ana.m@x.cz"]); assert.deepStrictEqual(s("ana"), ["ana.m@x.cz", "info@ana.cz"]); assert.deepStrictEqual(s("ma an"), ["ana.m@x.cz"])
assert.deepStrictEqual(s("duro"), ["dn@x.cz"]); assert.deepStrictEqual(s("a"), []); assert.deepStrictEqual(s("arić"), []); assert.deepStrictEqual(s(""), [])
assert.deepStrictEqual(s("ana.m@x.cz, ana"), ["info@ana.cz"]); assert.deepStrictEqual(s("ana.m@x.cz"), []); assert.deepStrictEqual(s("ana, dn@x.cz", 3), ["ana.m@x.cz", "info@ana.cz"])
assert.deepStrictEqual(pickGuest("a@b.cz,mar", 10, "ana.m@x.cz"), { text: "a@b.cz, ana.m@x.cz, ", cursor: 20 })
assert.deepStrictEqual(pickGuest("mar, dn@x.cz", 3, "ana.m@x.cz"), { text: "ana.m@x.cz, dn@x.cz", cursor: 12 })
assert.deepStrictEqual(parseGuests(pickGuest("mar", 3, "ana.m@x.cz").text), ["ana.m@x.cz"])
// Dates and times
assert.strictEqual(timeChoices("").length, 48); assert.deepStrictEqual(timeChoices("09:00").slice(0, 5).map(c => c.time + " " + c.length), ["09:15 15", "09:30 30", "09:45 45", "10:00 60", "10:30 90"]); assert.deepStrictEqual(timeChoices("23:50"), [])
assert.deepStrictEqual([stepDate("2026-12-31", 1), stepDate("2027-03-01", -1)], ["2027-01-01", "2027-02-28"]); assert.deepStrictEqual([stepTime("09:00", 1), stepTime("09:10", 1), stepTime("09:10", -1), stepTime("00:00", -1), stepTime("23:50", 1)], ["09:15", "09:15", "09:00", "00:00", "23:45"])
console.log("OK")
