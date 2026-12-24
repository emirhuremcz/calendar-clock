import QtQuick
import Quickshell
import Quickshell.Io

// The texts in i18n/ in the language of the system: that language, its base, then English.
// words.py does the same for the notifications.
Item {
  id: root
  property url directory

  // LANGUAGE, LC_ALL, LC_MESSAGES, LANG: the first that is set, as programs usually do.
  readonly property string language: {
    var names = [(Quickshell.env("LANGUAGE") || "").split(":")[0], Quickshell.env("LC_ALL"), Quickshell.env("LC_MESSAGES"), Quickshell.env("LANG")]
    var code = names.filter(function(name) { return name })[0] || "en"
    var parts = /^([a-z]{2,3})(?:[_-]([A-Za-z]{2}))?/.exec(code)
    return parts === null ? "en" : parts[2] ? parts[1] + "-" + parts[2].toUpperCase() : parts[1]
  }
  readonly property string base: language.split("-")[0]
  // Day and month names go with the texts, so that a sentence is in one language.
  readonly property string dateLocale: Object.keys(own).length || base === "en" ? language.replace("-", "_") : "en"
  readonly property var own: Object.assign({}, read(baseFile), read(languageFile))
  readonly property var english: read(englishFile)

  function read(file) { try { return JSON.parse(file.text() || "{}") } catch (e) { return ({}) } }
  function path(code) { return decodeURIComponent(String(directory).replace(/^file:\/\//, "")) + "/" + code + ".json" }

  FileView { id: englishFile; path: root.path("en"); blockLoading: true; printErrors: false }
  FileView { id: baseFile; path: root.path(root.base); blockLoading: true; printErrors: false }
  FileView { id: languageFile; path: root.path(root.language); blockLoading: true; printErrors: false }

  function plural(n) {
    var ten = n % 10, hundred = n % 100
    if (["ru", "uk", "hr", "sr", "bs"].indexOf(base) >= 0) return ten === 1 && hundred !== 11 ? "one" : ten >= 2 && ten <= 4 && (hundred < 12 || hundred > 14) ? "few" : base === "ru" || base === "uk" ? "many" : "other"
    if (base === "pl") return n === 1 ? "one" : ten >= 2 && ten <= 4 && (hundred < 12 || hundred > 14) ? "few" : "many"
    if (base === "cs" || base === "sk") return n === 1 ? "one" : n >= 2 && n <= 4 ? "few" : "other"
    if (base === "fr" || language === "pt-BR") return n < 2 ? "one" : "other"
    return n === 1 ? "one" : "other"
  }

  function t(key, fallback) {
    var value = own[key] || english[key]
    if (value && typeof value === "object") value = value.other
    return typeof value === "string" && value !== "" ? value : fallback !== undefined ? fallback : key
  }
  function tn(key, count) {
    if (own[key]) return own[key][plural(count)] || own[key].other
    return english[key] ? english[key][count === 1 ? "one" : "other"] : key
  }
}
