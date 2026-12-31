import QtQuick
import "kit"

// The accounts, and under each its calendars with their switches. A click on
// either one shows what can be done with it.
Column {
  id: view

  property var texts
  property var list: []
  property color foreground
  property string fontFamily
  property bool busy: false
  property string notice: ""
  property bool noticeIsError: false
  property bool askPrimary: false
  // A field with the keyboard keeps the panel's own keys out of the way.
  readonly property bool typing: activeField !== null && activeField.activeFocus
  property Item activeField: null

  signal switched(string id, bool on)
  signal passwordEntered(string id, string password)
  signal renamed(string id, string name, bool account)
  signal syncRequested()
  signal findRequested(string id)
  signal signInRequested(string id)
  signal installRequested()
  property var missing: []
  property bool keyringRuns: true
  // Address books for the guests; reading: they are being asked right now.
  property var books: []
  property bool reading: false
  readonly property string bookId: (books.filter(function(book) { return book.isDefault })[0] || { id: "" }).id
  signal bookChosen(string id)
  // Signed in to in Online Accounts, but turned down by their server.
  property var refused: []
  signal leftOut(var account)
  // Removed here, but still signed in to there.
  property var removed: []
  signal addedBack(var account)
  signal importRequested(string primaryPassword)
  signal changed(var command)
  signal onlineRequested()
  property bool signingIn: false
  property bool syncing: false
  readonly property string defaultId: (writable.filter(function(entry) { return entry.isDefault })[0] || { id: "" }).id
  readonly property var writable: list.filter(function(entry) { return entry.canWrite })
  signal linkEntered(string url)

  // What is open: "account" or "calendar" and its id, and the question being asked.
  property string openKind: ""
  property string openId: ""
  property string asking: ""     // "", name, password, color or remove
  property string adding: ""     // "", choose or ics

  readonly property var colors: ["#7aa2f7", "#7dcfff", "#73daca", "#9ece6a", "#e0af68", "#ff9e64", "#f7768e", "#bb9af7", "#c0caf5"]

  function reset() {
    notice = ""
    askPrimary = false
    openId = ""
    asking = ""
    if (list.length === 0) adding = "choose"  // nothing here yet: say what there is
    // What was typed stays: copying from the browser closes the panel.
  }

  function toggle(kind, id) {
    var same = openKind === kind && openId === id
    asking = ""
    notice = ""
    openKind = kind
    openId = same ? "" : id
  }

  function clearFields() {
    urlField.text = ""
  }

  function submit() {
    if (busy || urlField.text.trim() === "") return
    linkEntered(urlField.text)
  }

  function startAdding(kind) {
    notice = ""
    clearFields()
    adding = kind
    if (kind === "ics") urlField.forceActiveFocus()
  }

  component Choice: Button {
    enabled: !view.busy
    bordered: true
    fontSize: Theme.bodySmall
    foreground: view.foreground
    fontFamily: view.fontFamily
  }

  component Entry: TextField {
    width: view.width
    foreground: view.foreground
    font.family: view.fontFamily
    onActiveFocusChanged: if (activeFocus) view.activeField = this
    onAccepted: view.submit()
  }

  // Asks for one line and hands it over with Enter.
  component Ask: TextField {
    property string start: ""
    signal given(string value)
    foreground: view.foreground
    font.family: view.fontFamily
    onActiveFocusChanged: if (activeFocus) view.activeField = this
    onVisibleChanged: if (visible) { text = start; selectAll(); forceActiveFocus() }
    onAccepted: { given(text); if (password) text = "" }
  }

  component Words: Text {
    textFormat: Text.PlainText
    elide: Text.ElideRight
    color: view.foreground
    font.family: view.fontFamily
    font.pixelSize: Theme.body
  }

  // "Remove?" with its two answers.
  component AskRemove: Flow {
    property string question: ""
    signal confirmed()
    spacing: Theme.space(6)
    Words {
      height: yes.height
      width: Math.min(implicitWidth, parent.width)
      verticalAlignment: Text.AlignVCenter
      text: parent.question
      color: Theme.urgent
      font.pixelSize: Theme.bodySmall
    }
    Choice { id: yes; text: view.texts.t("remove"); foreground: Theme.urgent; onClicked: parent.confirmed() }
    Choice { text: view.texts.t("cancel"); onClicked: view.asking = "" }
  }

  readonly property var accounts: {
    var found = []
    for (var i = 0; i < list.length; i++) {
      var id = list[i].accountId
      if (found.some(function(account) { return account.id === id })) continue
      var own = list.filter(function(entry) { return entry.accountId === id })
      var on = own.filter(function(entry) { return entry.enabled })
      var bad = ["password", "server", "network", "thunderbird"].filter(function(status) {
        return on.some(function(entry) { return entry.status === status })
      })
      found.push({ id: id, name: list[i].account, kind: list[i].kind, user: list[i].user, count: own.length, on: on.length > 0, trouble: bad[0] || "" })
    }
    return found
  }

  spacing: Theme.space(14)

  Flow {
    visible: view.missing.length > 0
    width: parent.width
    spacing: Theme.space(8)

    Words {
      width: Math.min(implicitWidth, parent.width)
      height: installButton.height
      verticalAlignment: Text.AlignVCenter
      text: view.texts.tn("missing", view.missing.length).arg(Theme.number(view.missing.length)).arg(view.missing.join(", "))
      color: Theme.urgent
      font.pixelSize: Theme.bodySmall
    }
    Choice { id: installButton; text: view.texts.t("install"); onClicked: view.installRequested() }
  }

  Words {
    visible: !view.keyringRuns
    width: parent.width
    wrapMode: Text.Wrap
    text: view.texts.t("noKeyring")
    color: Theme.urgent
    font.pixelSize: Theme.bodySmall
  }

  component Setting: Row {
    property alias label: settingName.text
    property alias choice: dropdown
    property string current: ""
    signal chosen(string value)
    width: view.width
    spacing: Theme.space(10)

    Words {
      id: settingName
      width: Theme.space(180)
      height: dropdown.height
      verticalAlignment: Text.AlignVCenter
    }
    Dropdown {
      id: dropdown
      width: Math.min(Theme.space(280), view.width - Theme.space(190))
      showLabel: false
      value: parent.current
      foreground: view.foreground
      fontFamily: view.fontFamily
      onChanged: function(value) {
        // Back to what is stored, which follows once the change is made.
        dropdown.value = Qt.binding(function() { return dropdown.parent.current })
        if (value !== parent.current) parent.chosen(value)
      }
    }
  }

  Setting {
    visible: view.writable.length > 0
    z: 2
    label: view.texts.t("defaultCalendar")
    current: view.defaultId
    choice.enabled: !view.busy
    choice.options: view.writable.map(function(entry) { return { value: entry.id, label: entry.name } })
    onChosen: function(value) { view.changed(["default", value]) }
  }
  Setting {
    visible: view.books.length > 0
    z: 1
    label: view.texts.t("defaultBook")
    current: view.bookId
    choice.enabled: !view.reading
    choice.options: view.books.map(function(book) { return { value: book.id, label: view.texts.t("bookCount").arg(book.name).arg(Theme.number(book.count)) } })
    onChosen: function(value) { view.bookChosen(value) }
  }

  Repeater {
    model: view.accounts

    Column {
      id: group
      required property var modelData
      readonly property bool opened: view.openKind === "account" && view.openId === modelData.id
      width: view.width
      spacing: Theme.space(6)

      Item {
        width: parent.width
        height: Math.max(accountName.implicitHeight, accountState.implicitHeight) + Theme.space(4)

        MouseArea {
          anchors.fill: parent
          cursorShape: Qt.PointingHandCursor
          onClicked: view.toggle("account", group.modelData.id)
        }
        Words {
          id: accountName
          anchors.left: parent.left
          anchors.right: accountState.left
          anchors.rightMargin: Theme.space(10)
          anchors.verticalCenter: parent.verticalCenter
          text: group.modelData.name
          font.bold: true
        }
        Words {
          id: accountState
          anchors.right: parent.right
          anchors.verticalCenter: parent.verticalCenter
          text: view.texts.t("kind." + group.modelData.kind)
            + (group.modelData.on ? "  ·  " + view.texts.t(group.modelData.trouble === "" ? "ok" : "short." + group.modelData.trouble) : "")
          color: group.modelData.trouble !== "" ? Theme.urgent : Theme.faint(view.foreground, 1.6)
          font.pixelSize: Theme.caption
        }
      }

      Words {
        visible: group.opened && group.modelData.user !== "" && group.modelData.user !== group.modelData.name
        width: parent.width
        text: group.modelData.user
        color: Theme.faint(view.foreground, 1.6)
        font.pixelSize: Theme.caption
      }

      Flow {
        visible: group.opened && view.asking === ""
        width: parent.width
        spacing: Theme.space(6)

        Choice { text: view.texts.t("rename"); onClicked: view.asking = "name" }
        Choice {
          visible: group.modelData.kind === "caldav" && group.modelData.trouble !== "password"
          text: view.texts.t("changePassword")
          onClicked: view.asking = "password"
        }
        Choice {
          visible: group.modelData.kind !== "thunderbird" && group.modelData.kind !== "ics"
          text: view.texts.t("find")
          onClicked: view.findRequested(group.modelData.id)
        }
        Choice {
          visible: group.modelData.kind !== "thunderbird"
          enabled: !view.busy && !view.syncing
          text: view.texts.t(view.syncing ? "syncing" : "syncNow")
          onClicked: view.syncRequested()
        }
        Choice {
          text: view.texts.t("removeAccount")
          foreground: Theme.urgent
          onClicked: view.asking = "remove"
        }
      }

      Ask {
        visible: group.opened && view.asking === "name"
        width: parent.width
        start: group.modelData.name
        placeholderText: view.texts.t("accountName")
        onGiven: function(value) { view.renamed(group.modelData.id, value, true) }
      }
      Ask {
        visible: group.opened && view.asking === "password"
        width: parent.width
        password: true
        placeholderText: view.texts.t("enterPassword")
        onGiven: function(value) { if (value !== "") view.passwordEntered(group.modelData.id, value) }
      }
      AskRemove {
        visible: group.opened && view.asking === "remove"
        width: parent.width
        question: view.texts.tn("removeAccountAsk", group.modelData.count).arg(Theme.number(group.modelData.count))
        onConfirmed: view.changed(["remove-account", group.modelData.id])
      }

      // Without a sign-in nothing else helps, so this shows by itself.
      Flow {
        visible: group.modelData.trouble === "password" && group.modelData.kind !== "caldav"
        width: parent.width
        Choice {
          enabled: !view.busy || view.signingIn
          text: view.texts.t(view.signingIn ? "onlineWaiting" : "signInAgain")
          onClicked: view.signInRequested(group.modelData.id)
        }
      }
      TextField {
        visible: group.modelData.trouble === "password" && group.modelData.kind === "caldav"
        width: parent.width
        password: true
        placeholderText: view.texts.t("enterPassword")
        foreground: view.foreground
        font.family: view.fontFamily
        onActiveFocusChanged: if (activeFocus) view.activeField = this
        onAccepted: {
          if (text !== "") view.passwordEntered(group.modelData.id, text)
          text = ""
        }
      }

      Repeater {
        model: view.list.filter(function(entry) { return entry.accountId === group.modelData.id })

        Column {
          id: entry
          required property var modelData
          readonly property bool opened: view.openKind === "calendar" && view.openId === modelData.id
          width: group.width
          spacing: Theme.space(4)

          Item {
            width: parent.width
            height: Math.max(toggle.height, words.height)
            opacity: entry.modelData.enabled ? 1 : 0.55

            MouseArea {
              anchors.fill: parent
              cursorShape: Qt.PointingHandCursor
              onClicked: view.toggle("calendar", entry.modelData.id)
            }

            Rectangle {
              id: dot
              anchors.left: parent.left
              anchors.leftMargin: Theme.space(8)
              anchors.verticalCenter: parent.verticalCenter
              width: Theme.space(10)
              height: width
              radius: width / 2
              color: entry.modelData.color
            }

            Column {
              id: words
              anchors.left: dot.right
              anchors.leftMargin: Theme.space(10)
              anchors.right: toggle.left
              anchors.rightMargin: Theme.space(10)
              anchors.verticalCenter: parent.verticalCenter

              Words {
                width: parent.width
                text: entry.modelData.name + (entry.modelData.isDefault ? "  ·  " + view.texts.t("default") : "")
              }
              Words {
                readonly property string trouble: !entry.modelData.enabled || entry.modelData.status === "ok" ? "" : entry.modelData.status
                width: parent.width
                visible: text !== ""
                text: trouble !== "" ? view.texts.t("status." + trouble)
                  : entry.modelData.pending ? view.texts.t("status.pending")
                  : entry.modelData.offline ? view.texts.t("thunderbird")
                  : entry.modelData.enabled && !entry.modelData.canWrite ? view.texts.t("readOnly") : ""
                color: trouble !== "" ? Theme.urgent : Theme.faint(view.foreground, 1.6)
                font.pixelSize: Theme.caption
              }
            }

            GreenSwitch {
              id: toggle
              anchors.right: parent.right
              anchors.verticalCenter: parent.verticalCenter
              checked: entry.modelData.enabled
              interactive: !view.busy
              foreground: view.foreground
              onToggled: view.switched(entry.modelData.id, !entry.modelData.enabled)
            }
          }

          Flow {
            visible: entry.opened && view.asking === ""
            width: parent.width
            spacing: Theme.space(6)

            Choice { text: view.texts.t("rename"); onClicked: view.asking = "name" }
            Choice { text: view.texts.t("color"); onClicked: view.asking = "color" }
            Choice {
              visible: entry.modelData.canChooseSource
              text: view.texts.t(entry.modelData.offline ? "fromServer" : "fromThunderbird")
              onClicked: view.changed([entry.modelData.offline ? "server" : "offline", entry.modelData.id])
            }
            Choice {
              text: view.texts.t("remove")
              foreground: Theme.urgent
              onClicked: view.asking = "remove"
            }
          }

          Ask {
            visible: entry.opened && view.asking === "name"
            width: parent.width
            start: entry.modelData.name
            placeholderText: view.texts.t("calendarName")
            onGiven: function(value) { if (value.trim() !== "") view.renamed(entry.modelData.id, value, false) }
          }
          Flow {
            visible: entry.opened && view.asking === "color"
            width: parent.width
            spacing: Theme.space(8)

            Repeater {
              model: view.colors

              Rectangle {
                id: swatch
                required property string modelData
                width: Theme.space(24)
                height: width
                radius: width / 2
                color: modelData
                border.width: entry.modelData.color.toLowerCase() === modelData ? Theme.space(3) : 0
                border.color: view.foreground

                MouseArea {
                  anchors.fill: parent
                  enabled: !view.busy
                  cursorShape: Qt.PointingHandCursor
                  onClicked: view.changed(["color", entry.modelData.id, swatch.modelData])
                }
              }
            }
          }
          AskRemove {
            visible: entry.opened && view.asking === "remove"
            width: parent.width
            question: view.texts.t("removeAsk")
            onConfirmed: view.changed(["remove", entry.modelData.id])
          }
        }
      }
    }
  }

  Repeater {
    model: view.refused

    Column {
      id: turnedDown
      required property var modelData
      width: view.width
      spacing: Theme.space(6)

      Item {
        width: parent.width
        height: refusedName.implicitHeight + Theme.space(4)
        Words {
          id: refusedName
          anchors.left: parent.left
          anchors.right: refusedState.left
          anchors.rightMargin: Theme.space(10)
          anchors.verticalCenter: parent.verticalCenter
          text: turnedDown.modelData.user
          font.bold: true
        }
        Words {
          id: refusedState
          anchors.right: parent.right
          anchors.verticalCenter: parent.verticalCenter
          text: view.texts.t("kind." + turnedDown.modelData.service.split(" ")[0]) + "  ·  " + view.texts.t("short." + turnedDown.modelData.status)
          color: Theme.urgent
          font.pixelSize: Theme.caption
        }
      }
      Flow {
        width: parent.width
        spacing: Theme.space(6)
        Choice {
          enabled: !view.busy || view.signingIn
          text: view.texts.t(view.signingIn ? "onlineWaiting" : "onlineOpen")
          onClicked: view.onlineRequested()
        }
        Choice {
          text: view.texts.t("remove")
          foreground: Theme.urgent
          onClicked: view.leftOut(turnedDown.modelData)
        }
      }
    }
  }

  Repeater {
    model: view.removed

    Item {
      id: gone
      required property var modelData
      width: view.width
      height: backButton.height

      Words {
        anchors.left: parent.left
        anchors.right: goneState.left
        anchors.rightMargin: Theme.space(10)
        anchors.verticalCenter: parent.verticalCenter
        text: gone.modelData.user
        color: Theme.faint(view.foreground, 1.6)
      }
      Words {
        id: goneState
        anchors.right: backButton.left
        anchors.rightMargin: Theme.space(10)
        anchors.verticalCenter: parent.verticalCenter
        text: view.texts.t("kind." + gone.modelData.service.split(" ")[0]) + "  ·  " + view.texts.t("removed")
        color: Theme.faint(view.foreground, 1.6)
        font.pixelSize: Theme.caption
      }
      Choice {
        id: backButton
        anchors.right: parent.right
        text: view.texts.t("addBack")
        onClicked: view.addedBack(gone.modelData)
      }
    }
  }

  TextField {
    visible: view.askPrimary
    width: parent.width
    password: true
    placeholderText: view.texts.t("primaryPassword")
    foreground: view.foreground
    font.family: view.fontFamily
    onActiveFocusChanged: if (activeFocus) view.activeField = this
    onAccepted: {
      if (text !== "") view.importRequested(text)
      text = ""
    }
  }

  Entry { id: urlField; visible: view.adding === "ics"; placeholderText: view.texts.t("icsLink") }

  Flow {
    width: parent.width
    spacing: Theme.space(8)

    Choice {
      visible: view.adding === ""
      text: view.texts.t("addAccount")
      onClicked: view.startAdding("choose")
    }

    // Its window signs in; the wait can be called off.
    Choice {
      visible: view.adding === "choose"
      enabled: !view.busy || view.signingIn
      text: view.texts.t(view.signingIn ? "onlineWaiting" : "onlineAccounts")
      onClicked: view.onlineRequested()
    }
    Choice { visible: view.adding === "choose"; text: view.texts.t("icsLink"); onClicked: view.startAdding("ics") }
    Choice { visible: view.adding === "choose"; text: "Thunderbird"; onClicked: view.importRequested("") }

    Choice {
      visible: view.adding === "ics"
      text: view.texts.t("add")
      onClicked: view.submit()
    }
    Choice {
      visible: view.adding !== ""
      text: view.texts.t("cancel")
      onClicked: view.startAdding("")
    }
    Text {
      width: Math.min(implicitWidth, view.width)
      wrapMode: Text.Wrap
      textFormat: Text.PlainText
      text: view.busy ? view.texts.t("working") : view.signingIn && view.adding === "choose" ? view.texts.t("onlineAccountsHint") : view.notice
      color: view.noticeIsError && !view.busy ? Theme.urgent : Theme.faint(view.foreground, 1.4)
      font.family: view.fontFamily
      font.pixelSize: Theme.caption
    }
  }
}
