import QtQuick

// Drawn, so that no icon font is needed: left, right, down, add, list or settings.
Canvas {
  id: root
  property string name
  property color ink: Theme.foreground
  property int size: Theme.space(16)
  width: size
  height: size
  onNameChanged: requestPaint()
  onInkChanged: requestPaint()
  onSizeChanged: requestPaint()
  onPaint: {
    var c = getContext("2d"), s = size / 16
    function line(points) { c.beginPath(); c.moveTo(points[0] * s, points[1] * s); for (var i = 2; i < points.length; i += 2) c.lineTo(points[i] * s, points[i + 1] * s); c.stroke() }
    function knob(x, y) { c.beginPath(); c.arc(x * s, y * s, 2 * s, 0, 2 * Math.PI); c.fill() }
    c.reset()
    c.strokeStyle = ink
    c.fillStyle = ink
    c.lineWidth = 1.6 * s
    c.lineCap = "round"
    c.lineJoin = "round"
    if (name === "left") line([10, 3, 5, 8, 10, 13])
    else if (name === "right") line([6, 3, 11, 8, 6, 13])
    else if (name === "down") line([3, 6, 8, 11, 13, 6])
    else if (name === "add") { line([8, 3, 8, 13]); line([3, 8, 13, 8]) }
    else if (name === "list") for (var y = 4; y <= 12; y += 4) { line([2, y, 2.2, y]); line([5.5, y, 14, y]) }
    else if (name === "settings") { line([2, 5, 14, 5]); line([2, 11, 14, 11]); knob(10.5, 5); knob(5.5, 11) }
  }
}
