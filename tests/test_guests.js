// Picking guests from the address book; run with node.
const assert = require("assert"), fs = require("fs")
const code = fs.readFileSync(__dirname + "/../Events.js", "utf8").replace(".pragma library", "")
const { suggestGuests, pickGuest, parseGuests } = new Function(code + "; return { suggestGuests, pickGuest, parseGuests }")()
const people = [{ name: "Ana Marić", email: "ana.m@x.cz" }, { name: "Đuro Novak", email: "dn@x.cz" }, { name: "", email: "info@ana.cz" }]
const s = (text, cursor = text.length) => suggestGuests(people, text, cursor, 5).map(p => p.email)
assert.deepStrictEqual(s("maric"), ["ana.m@x.cz"]); assert.deepStrictEqual(s("ana"), ["ana.m@x.cz", "info@ana.cz"]); assert.deepStrictEqual(s("ma an"), ["ana.m@x.cz"])
assert.deepStrictEqual(s("duro"), ["dn@x.cz"]); assert.deepStrictEqual(s("a"), []); assert.deepStrictEqual(s("arić"), []); assert.deepStrictEqual(s(""), [])
assert.deepStrictEqual(s("ana.m@x.cz, ana"), ["info@ana.cz"]); assert.deepStrictEqual(s("ana.m@x.cz"), []); assert.deepStrictEqual(s("ana, dn@x.cz", 3), ["ana.m@x.cz", "info@ana.cz"])
assert.deepStrictEqual(pickGuest("a@b.cz,mar", 10, "ana.m@x.cz"), { text: "a@b.cz, ana.m@x.cz, ", cursor: 20 })
assert.deepStrictEqual(pickGuest("mar, dn@x.cz", 3, "ana.m@x.cz"), { text: "ana.m@x.cz, dn@x.cz", cursor: 12 })
assert.deepStrictEqual(parseGuests(pickGuest("mar", 3, "ana.m@x.cz").text), ["ana.m@x.cz"])
console.log("OK")
