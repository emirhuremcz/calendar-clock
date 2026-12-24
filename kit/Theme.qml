pragma Singleton
import QtQuick
import qs.Commons
import qs.Commons as Commons

// All that the calendar's screens know of Omarchy is in this folder. Another
// desktop needs its own six files with these names, and the screens stay as they are.
QtObject {
  readonly property color accent: Commons.Color.accent
  readonly property color urgent: Commons.Color.urgent
  readonly property color background: Commons.Color.popups.background
  readonly property int cornerRadius: Style.cornerRadius
  readonly property int controlHeight: Style.spacing.controlHeight

  // Font sizes.
  readonly property int caption: Style.font.caption
  readonly property int bodySmall: Style.font.bodySmall
  readonly property int body: Style.font.body
  readonly property int subtitle: Style.font.subtitle

  function space(px) { return Style.space(px) }
  function duration(ms) { return Style.duration(ms) }  // 0 with animations off
  function hoverFill(foreground) { return Style.hoverFillFor(foreground, Commons.Color.accent) }
  function selectionFill(foreground) { return Style.selectionFillFor(foreground, Commons.Color.accent) }
  function faint(color, by) { return Qt.darker(color, by) }  // quieter words
  function number(value) { return Commons.I18n.formatNumber(value) }
}
