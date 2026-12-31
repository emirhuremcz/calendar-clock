import QtQuick
import QtQuick.Controls.Basic as Controls
import "kit"

// What the right button offers on a day of the month.
Controls.Popup {
  id: menu

  property var texts
  property color foreground
  property string fontFamily
  property string dayKey: ""
  signal adding(string day)
  signal dismissed()
  property bool picked: false

  function openAt(cell, point, day) {
    parent = cell
    dayKey = day
    x = point.x
    y = point.y
    open()
  }

  // The mouse is on a day: another one than this menu's closes it. A moment later, since the
  // menu lies over other days and may only be on its way to be hovered itself.
  function passed(day) { if (visible && day !== dayKey) leaving.restart() }
  property Timer leaving: Timer { interval: 120; onTriggered: if (!over.hovered) menu.close() }

  // Only once it is gone: closing gives the keyboard back, which the new form then takes.
  onClosed: {
    var add = picked
    picked = false
    if (add) Qt.callLater(function() { menu.adding(menu.dayKey) })
    else menu.dismissed()
  }

  margins: Theme.space(4)  // moves in from the window's edge
  padding: Theme.space(4)
  focus: true
  closePolicy: Controls.Popup.CloseOnEscape | Controls.Popup.CloseOnPressOutside
  background: Rectangle { radius: Theme.cornerRadius; color: Theme.background; border.width: 1; border.color: Qt.alpha(menu.foreground, 0.3); HoverHandler { id: over } }
  contentItem: Button {
    text: menu.texts.t("new")
    foreground: menu.foreground
    fontFamily: menu.fontFamily
    fontSize: Theme.bodySmall
    onClicked: { menu.picked = true; menu.close() }
  }
}
