import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui as Ui

// The box around a text area, the same as around a TextField.
Ui.BorderSurface {
  property bool focused: false
  property color foreground
  radius: Style.cornerRadius
  color: Style.controlFill(focused, false, foreground, Commons.Color.accent)
  borderSpec: Border.controlSpec(focused ? "focus" : "normal", foreground, Commons.Color.accent)
}
