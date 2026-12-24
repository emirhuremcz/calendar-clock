import QtQuick
import QtQuick.Controls.Basic as Controls

Controls.ComboBox {
  property string value
  property var options: []
  property bool showLabel: true
  property color foreground
  property string fontFamily
  signal changed(string value)
  model: options.map(function(o) { return o.label })
  currentIndex: options.findIndex(function(o) { return o.value === value })
  implicitHeight: 30
  onActivated: function(index) { changed(options[index].value) }
}
