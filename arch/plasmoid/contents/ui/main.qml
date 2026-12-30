import QtQuick
import QtQuick.Layouts
import QtQuick.Window
import org.kde.kirigami as Kirigami
import org.kde.plasma.components as PlasmaComponents
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.plasma5support as P5Support
import org.kde.plasma.plasmoid

// The time in KDE's panel. A click opens the calendar next to it.
PlasmoidItem {
  id: root

  property date now: new Date()
  readonly property bool upright: Plasmoid.formFactor === PlasmaCore.Types.Vertical
  // Without seconds, which a system with no language set has in its short form too.
  readonly property string time: now.toLocaleTimeString(Qt.locale(), Qt.locale().timeFormat(Locale.ShortFormat).replace(/[:.]ss?/, ""))

  preferredRepresentation: compactRepresentation
  toolTipMainText: now.toLocaleDateString(Qt.locale(), Locale.LongFormat)
  toolTipSubText: ""

  // Short steps, so it is right again soon after the computer slept.
  Timer {
    running: true
    repeat: true
    interval: 1000
    onTriggered: { var next = new Date(); if (next.getMinutes() !== root.now.getMinutes() || next - root.now > 60000 || next < root.now) root.now = next }
  }

  P5Support.DataSource {
    id: command
    engine: "executable"
    onNewData: function(source) { disconnectSource(source) }
  }

  function toggle(item) {
    var edge = Plasmoid.location === PlasmaCore.Types.BottomEdge ? "bottom" : "top"
    var at = item.mapToItem(null, item.width / 2, 0).x / Math.max(1, item.Window.width)
    var side = Plasmoid.location === PlasmaCore.Types.LeftEdge ? "left" : Plasmoid.location === PlasmaCore.Types.RightEdge ? "right"
      : at < 0.33 ? "left" : at > 0.67 ? "right" : "center"
    command.connectSource("calendar-clock toggle " + edge + " " + side)
  }

  compactRepresentation: MouseArea {
    id: button
    Layout.minimumWidth: root.upright ? 0 : label.implicitWidth + 2 * Kirigami.Units.largeSpacing
    Layout.maximumWidth: root.upright ? Infinity : Layout.minimumWidth
    Layout.minimumHeight: root.upright ? label.implicitHeight + 2 * Kirigami.Units.largeSpacing : 0
    Accessible.role: Accessible.Button
    Accessible.name: label.text
    onClicked: root.toggle(button)

    PlasmaComponents.Label {
      id: label
      anchors.centerIn: parent
      width: root.upright ? parent.width : implicitWidth
      horizontalAlignment: Text.AlignHCenter
      wrapMode: root.upright ? Text.Wrap : Text.NoWrap
      textFormat: Text.PlainText
      text: root.upright ? root.time : root.now.toLocaleDateString(Qt.locale(), "ddd d MMM") + "  " + root.time
    }
  }
  fullRepresentation: Item {}
}
