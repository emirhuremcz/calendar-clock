import QtQuick
import Quickshell.Io

// Runs one of the Python scripts and hands its JSON answer back. Input
// goes through stdin, so what is typed never shows on a command line.
Item {
  id: helper

  property bool busy: false
  property var done: null
  property string input: ""
  property string answer: ""
  property bool exited: false
  property bool read: false
  property bool cancelled: false
  property var waiting: []

  // While one runs the next waits its turn; asking for the same again changes nothing.
  function run(args, line, callback) {
    if (busy) {
      var same = waiting.some(function(next) { return next.line === line && JSON.stringify(next.args) === JSON.stringify(args) })
      if (!same) waiting = waiting.concat([{ args: args, line: line, callback: callback }])
      return
    }
    busy = true
    exited = false
    read = false
    answer = ""
    cancelled = false
    done = callback
    input = line
    var script = decodeURIComponent(String(Qt.resolvedUrl(args[0])).replace(/^file:\/\//, ""))
    process.command = ["python3", "-B", script].concat(args.slice(1))
    process.stdinEnabled = true
    process.running = true
  }

  // Give up on it; the callback hears "cancelled".
  function cancel() {
    if (busy) { waiting = []; cancelled = true; process.signal(15) }
  }

  // The exit and the end of the output come in either order.
  function finish() {
    if (!exited || !read) return
    var data = null
    try { data = JSON.parse(answer) } catch (e) { data = { error: "failed" } }
    if (cancelled) data = { error: "cancelled" }
    var callback = done
    busy = false
    done = null
    if (callback) callback(data)
    if (!busy && waiting.length > 0) {
      var next = waiting[0]
      waiting = waiting.slice(1)
      run(next.args, next.line, next.callback)
    }
  }

  Process {
    id: process
    onStarted: {
      write(helper.input + "\n")
      helper.input = ""
      stdinEnabled = false
    }
    stdout: StdioCollector {
      waitForEnd: true
      onStreamFinished: {
        helper.answer = text
        helper.read = true
        helper.finish()
      }
    }
    onExited: {
      helper.exited = true
      helper.finish()
    }
  }
}
