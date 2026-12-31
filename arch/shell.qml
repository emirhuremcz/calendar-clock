//@ pragma UseQApplication
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import "kit"

// Calendar Clock without Omarchy: a window that a bar, a shortcut or anything else opens
// with "calendar-clock toggle". It stays in the background for syncing and reminders.
ShellRoot {
  id: shell

  // An update changes these files while they run. Loading them again on the spot makes quickshell crash later on.
  Component.onCompleted: Quickshell.watchFiles = false

  property bool open: false
  property var place: ({})  // where KDE's widget says it is
  readonly property var settings: { try { var found = JSON.parse(file.text() || "{}"); return found && typeof found === "object" && !Array.isArray(found) ? found : ({}) } catch (e) { return ({}) } }
  // Where the clock usually is: in KDE's panel at the bottom right, elsewhere in the middle of a bar on top.
  readonly property string side: ["left", "center", "right"].indexOf(settings.position) >= 0 ? settings.position : place.side ? place.side : Theme.kde ? "right" : "center"
  readonly property bool atBottom: ["top", "bottom"].indexOf(settings.edge) >= 0 ? settings.edge === "bottom" : place.edge ? place.edge === "bottom" : Theme.kde

  function change(name, value) {
    var next = Object.assign({}, settings)
    next[name] = value
    file.setText(JSON.stringify(next, null, 2) + "\n")
  }

  FileView {
    id: file
    path: (Quickshell.env("XDG_CONFIG_HOME") || Quickshell.env("HOME") + "/.config") + "/calendar-clock/settings.json"
    blockLoading: true
    watchChanges: true
    printErrors: false
    onFileChanged: reload()
  }
  Binding { target: Theme; property: "own"; value: shell.settings.theme && typeof shell.settings.theme === "object" ? shell.settings.theme : ({}) }

  IpcHandler {
    target: "calendar"
    function toggle(): void { shell.open = !shell.open }
    // Not "show": quickshell would take that for a command of its own.
    function present(): void { shell.open = true }
    function put(edge: string, side: string): void {
      if (["top", "bottom"].indexOf(edge) >= 0 && ["left", "center", "right"].indexOf(side) >= 0) shell.place = { edge: edge, side: side }
    }
    function dismiss(): void { shell.open = false }
    function agenda(): void { shell.open = true; main.showAgenda() }
    function state(): string { return shell.open ? main.view : "closed" }
    function health(): string { return main.eventsFailed ? "broken" : "ok" }
  }

  PanelWindow {
    id: window
    visible: shell.open
    color: "transparent"
    // The whole screen beside the bars, so that a click anywhere else closes it.
    anchors { top: true; bottom: true; left: true; right: true }
    WlrLayershell.namespace: "calendar-clock"
    WlrLayershell.layer: WlrLayer.Top
    WlrLayershell.keyboardFocus: shell.open ? WlrKeyboardFocus.Exclusive : WlrKeyboardFocus.None

    MouseArea { anchors.fill: parent; onClicked: shell.open = false }

    Rectangle {
      id: card
      readonly property int gap: Theme.space(8)
      width: Math.min(Theme.space(560), window.width - 2 * gap)
      height: Math.min(main.implicitHeight + Theme.space(36), window.height - 2 * gap)
      x: shell.side === "left" ? gap : shell.side === "right" ? window.width - width - gap : Math.round((window.width - width) / 2)
      y: shell.atBottom ? window.height - height - gap : gap
      radius: Theme.cornerRadius * 1.5
      color: Theme.background
      border.width: 1
      border.color: Qt.alpha(Theme.foreground, 0.18)

      MouseArea { anchors.fill: parent }

      Flickable {
        anchors.fill: parent
        anchors.margins: Theme.space(18)
        contentHeight: main.implicitHeight
        clip: contentHeight > height
        interactive: contentHeight > height
        boundsBehavior: Flickable.StopAtBounds

        Main {
          id: main
          width: parent.width
          height: implicitHeight
          room: window.height - 2 * card.gap - Theme.space(36)
          focus: true
          opened: shell.open
          agendaDays: [1, 7, 30].indexOf(shell.settings.agendaDays) >= 0 ? shell.settings.agendaDays : 7
          weekStartSetting: Number.isInteger(shell.settings.weekStart) ? shell.settings.weekStart : null
          onSettingChanged: function(name, value) { shell.change(name, value) }
          onCloseRequested: shell.open = false
        }
      }
    }
  }
}
