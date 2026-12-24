pragma Singleton
import QtQuick

// The layer in kit once more without Omarchy, for test_screens.py.
QtObject {
  readonly property color accent: "#7aa2f7"
  readonly property color urgent: "#f7768e"
  readonly property color background: "#1c1c1e"
  readonly property int cornerRadius: 6
  readonly property int controlHeight: 30
  readonly property int caption: 10
  readonly property int bodySmall: 11
  readonly property int body: 12
  readonly property int subtitle: 14
  function space(px) { return px }
  function duration(ms) { return ms }
  function hoverFill(foreground) { return Qt.alpha(foreground, 0.12) }
  function selectionFill(foreground) { return Qt.alpha(accent, 0.4) }
  function faint(color, by) { return Qt.darker(color, by) }
  function number(value) { return String(value) }
}
