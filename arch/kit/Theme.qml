pragma Singleton
import QtQuick
import Quickshell

// Where the colors come from, the first that has something to say: the person's own in
// settings.json, KDE's whole palette, or ours in light or dark with the desktop's accent.
// Qt follows the desktop's setting by itself, so a change shows at once.
QtObject {
  id: theme

  property var own: ({})  // "theme" in settings.json: background, foreground, accent, urgent, font, fontSize, radius, dark

  readonly property SystemPalette palette: SystemPalette { colorGroup: SystemPalette.Active }
  readonly property bool kde: (Quickshell.env("XDG_CURRENT_DESKTOP") || "").toUpperCase().split(":").indexOf("KDE") >= 0
  readonly property bool dark: own.dark !== undefined ? own.dark === true : kde ? palette.window.hslLightness < 0.5 : Application.styleHints.colorScheme !== Qt.ColorScheme.Light

  function pick(name, fromKde, forDark, forLight) {
    var mine = own[name]
    if (typeof mine === "string" && /^#[0-9a-fA-F]{6}$/.test(mine)) return mine
    return kde && own.dark === undefined ? fromKde : dark ? forDark : forLight
  }

  readonly property color background: pick("background", palette.window, "#1e1f24", "#fafafb")
  readonly property color foreground: pick("foreground", palette.windowText, "#eceef2", "#23252b")
  readonly property color accent: pick("accent", palette.highlight, "#7aa2f7", "#2f6feb")
  readonly property color urgent: pick("urgent", dark ? "#ff7b72" : "#c62828", "#ff7b72", "#c62828")
  readonly property string family: typeof own.font === "string" && own.font !== "" ? own.font : Application.font.family
  readonly property int body: Math.max(9, Math.min(30, Number(own.fontSize) || 13))
  readonly property int caption: Math.round(body * 0.85)
  readonly property int bodySmall: Math.round(body * 0.92)
  readonly property int subtitle: Math.round(body * 1.15)
  readonly property int title: Math.round(body * 1.9)

  readonly property int cornerRadius: own.radius !== undefined ? Math.max(0, Math.min(30, Number(own.radius) || 0)) : 7
  readonly property int controlHeight: space(30)

  function space(px) { return px <= 0 ? 0 : Math.max(1, Math.round(px * body / 13)) }
  function duration(ms) { return own.animations === false ? 0 : ms }
  function hoverFill(foreground) { return Qt.alpha(foreground, 0.1) }
  function selectionFill(foreground) { return Qt.alpha(accent, 0.4) }
  function faint(color, by) { return Qt.tint(background, Qt.alpha(color, 1 / by)) }  // quieter words, on light and dark
  function number(value) { return String(value) }
}
