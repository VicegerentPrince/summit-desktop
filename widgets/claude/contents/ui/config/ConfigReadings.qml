// Claude: how the card shows several accounts (with cca), which one it shows, and when the bars
// change colour. The layouts are small live previews of the card, and each account is a tile
// with its own limits, so the choice is made by looking rather than reading a list.
import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.plasma.plasma5support as P5Support

ColumnLayout {
    id: page
    spacing: Kirigami.Units.smallSpacing

    property bool cfg_warnColours
    property int cfg_warnAt
    property int cfg_alertAt
    property string cfg_account
    property bool cfg_pages

    // cca's accounts, when cca is installed (several Claude accounts side by side)
    property var accounts: []
    property string latest: ""
    readonly property bool several: accounts.length > 1
    P5Support.DataSource {
        engine: "executable"
        connectedSources: ["c=$(command -v cca || echo \"$HOME/.local/bin/cca\"); [ -x \"$c\" ] && \"$c\" usage --json 2>/dev/null"]
        onNewData: (source, data) => {
            try {
                const j = JSON.parse(data["stdout"])
                page.accounts = j.accounts || []
                page.latest = j.latest || ""
            } catch (e) { page.accounts = [] }
            disconnectSource(source)
        }
    }

    readonly property color fg: Kirigami.Theme.textColor
    readonly property color accent: Kirigami.Theme.highlightColor
    function tint(a) { return Qt.rgba(fg.r, fg.g, fg.b, a) }
    function used(a, key) { return a && a[key] ? Math.round(a[key].used) : -1 }
    function tone(p) {
        if (!page.cfg_warnColours || p < 0) return page.fg
        return p >= page.cfg_alertAt ? "#FF453A" : p >= page.cfg_warnAt ? "#FF9F0A" : page.fg
    }
    // the preview shows your own accounts when there are some, made-up ones otherwise
    readonly property var live: accounts.find(a => a.name === latest) || null
    readonly property var picked: accounts.find(a => a.name === cfg_account) || live
    // four accounts, always with the one on top among them
    readonly property var sample: several
        ? (accounts.slice(0, 4).some(a => picked && a.name === picked.name) || !picked
           ? accounts.slice(0, 4) : accounts.slice(0, 3).concat([picked])) : [
        { name: "work", five_hour: { used: 27 }, seven_day: { used: 29 }, running: 1 },
        { name: "personal", five_hour: { used: 62 }, seven_day: { used: 41 }, running: 0 },
        { name: "client", five_hour: { used: 8 }, seven_day: { used: 93 }, running: 0 }]
    readonly property var head: sample.find(a => a.name === page.cfg_account) || sample.find(a => a.name === page.latest) || sample[0]

    // A tile you pick by clicking: a soft panel, with the accent ring and a tick when chosen
    component Choice: Rectangle {
        id: choice
        property bool chosen: false
        property string title
        property string hint: ""
        property bool nameFirst: false
        default property alias art: stage.data
        signal picked()
        implicitHeight: col.implicitHeight + 2 * Kirigami.Units.largeSpacing
        radius: Kirigami.Units.cornerRadius * 2
        color: chosen ? Qt.rgba(page.accent.r, page.accent.g, page.accent.b, 0.10)
                      : hit.containsMouse ? page.tint(0.06) : page.tint(0.03)
        border.width: chosen ? 2 : 1
        border.color: chosen ? page.accent : page.tint(hit.containsMouse ? 0.22 : 0.12)
        Behavior on color { ColorAnimation { duration: Kirigami.Units.shortDuration } }
        Behavior on border.color { ColorAnimation { duration: Kirigami.Units.shortDuration } }
        Accessible.role: Accessible.RadioButton
        Accessible.name: title
        Accessible.checked: chosen
        activeFocusOnTab: true
        Keys.onSpacePressed: picked()
        Keys.onReturnPressed: picked()

        GridLayout {
            id: col
            columns: 1
            rowSpacing: Kirigami.Units.smallSpacing
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.margins: Kirigami.Units.largeSpacing
            Item { id: stage; Layout.fillWidth: true; implicitHeight: childrenRect.height; Layout.row: choice.nameFirst ? 1 : 0 }
            RowLayout {
                Layout.row: choice.nameFirst ? 0 : 1
                Layout.fillWidth: true
                spacing: Kirigami.Units.smallSpacing
                QQC2.Label { Layout.fillWidth: true; text: choice.title; font.weight: Font.DemiBold; elide: Text.ElideRight }
                Kirigami.Icon {
                    source: "checkmark"
                    implicitWidth: Kirigami.Units.iconSizes.small
                    implicitHeight: implicitWidth
                    color: page.accent
                    opacity: choice.chosen ? 1 : 0
                    Behavior on opacity { NumberAnimation { duration: Kirigami.Units.shortDuration } }
                }
            }
            QQC2.Label {
                Layout.row: 2
                Layout.fillWidth: true
                visible: choice.hint !== ""
                text: choice.hint
                wrapMode: Text.Wrap
                font: Kirigami.Theme.smallFont
                opacity: 0.7
            }
        }
        Rectangle {   // keyboard focus ring
            anchors.fill: parent
            anchors.margins: -3
            radius: parent.radius + 3
            color: "transparent"
            border.width: 2
            border.color: page.accent
            visible: choice.activeFocus
            opacity: 0.6
        }
        MouseArea {
            id: hit
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: { choice.forceActiveFocus(); choice.picked() }
        }
    }

    // A thin bar, as on the card
    component Bar: Rectangle {
        property int pct: 0
        implicitHeight: 3
        radius: 1.5
        color: page.tint(0.16)
        Rectangle {
            width: Math.max(parent.height, parent.width * Math.max(0, Math.min(1, parent.pct / 100)))
            height: parent.height
            radius: parent.radius
            visible: parent.pct > 0
            color: page.tone(parent.pct)
        }
    }

    // The card in miniature: a 5-hour and a weekly figure with their bars
    component MiniTop: Item {
        property var acct
        implicitHeight: 46
        Row {
            anchors.fill: parent
            anchors.margins: 0
            spacing: 12
            Repeater {
                model: [["5-hour", "five_hour"], ["week", "seven_day"]]
                Column {
                    required property var modelData
                    width: (parent.width - 12) / 2
                    spacing: 3
                    Text {
                        width: parent.width
                        elide: Text.ElideRight
                        text: (acct ? acct.name : "") + " · " + modelData[0]
                        color: page.tint(0.6)
                        font.pixelSize: 8
                    }
                    Text {
                        readonly property int p: page.used(acct, modelData[1])
                        text: (p < 0 ? "–" : p) + "<span style='font-size:8px'> %</span>"
                        textFormat: Text.StyledText
                        color: page.fg
                        font.pixelSize: 19
                        font.weight: Font.Light
                    }
                    Bar { width: parent.width; pct: Math.max(0, page.used(acct, modelData[1])) }
                }
            }
        }
    }

    // an account's 5-hour and weekly bars with their figures, as on an account tile
    component Bars: Column {
        property var acct
        height: 30
        spacing: 5
        Repeater {
            model: [["5h", "five_hour"], ["wk", "seven_day"]]
            Row {
                required property var modelData
                width: parent.width
                height: 10
                spacing: 5
                Text { width: 14; text: modelData[0]; color: page.tint(0.55); font.pixelSize: 8; anchors.verticalCenter: parent.verticalCenter }
                Bar {
                    anchors.verticalCenter: parent.verticalCenter
                    width: parent.width - 14 - 28 - 10
                    pct: Math.max(0, page.used(acct, modelData[1]))
                }
                Text {
                    width: 28
                    horizontalAlignment: Text.AlignRight
                    readonly property int p: page.used(acct, modelData[1])
                    text: p < 0 ? "–" : p + "%"
                    color: page.tint(0.8)
                    font.pixelSize: 8
                    anchors.verticalCenter: parent.verticalCenter
                }
            }
        }
    }

    component MiniCard: Rectangle {
        default property alias body: inside.data
        width: parent.width
        height: inside.childrenRect.height + 20
        radius: 10
        color: page.tint(0.05)
        border.width: 1
        border.color: page.tint(0.14)
        Item {
            id: inside
            anchors.fill: parent
            anchors.margins: 10
        }
    }

    // ---------------------------------------------------------------- layout

    SettingsGroup {
        visible: page.several || !page.cfg_pages
        QQC2.Label {
            text: "How the card shows your accounts"
            font.weight: Font.DemiBold
        }
        GridLayout {
            Layout.fillWidth: true
            columns: 2
            columnSpacing: Kirigami.Units.largeSpacing
            rowSpacing: Kirigami.Units.largeSpacing

            Choice {
                Layout.fillWidth: true
                Layout.preferredWidth: 1
                Layout.alignment: Qt.AlignTop
                title: "One at a time"
                hint: "Scroll over the card for the next account. The dots show where you are."
                chosen: page.cfg_pages
                onPicked: page.cfg_pages = true
                MiniCard {
                    Column {
                        width: parent.width
                        spacing: 8
                        MiniTop { width: parent.width; acct: page.head }
                        Item {
                            width: parent.width
                            height: 6
                            Rectangle { anchors.verticalCenter: parent.verticalCenter; width: (parent.width - dotRow.width - 12) / 2; height: 1; color: page.tint(0.16) }
                            Rectangle { anchors.verticalCenter: parent.verticalCenter; anchors.right: parent.right; width: (parent.width - dotRow.width - 12) / 2; height: 1; color: page.tint(0.16) }
                            Row {
                                id: dotRow
                                anchors.centerIn: parent
                                spacing: 3
                                Repeater {
                                    model: page.sample
                                    Rectangle {
                                        required property var modelData
                                        readonly property bool here: modelData.name === page.head.name
                                        width: here ? 10 : 4
                                        height: 4
                                        radius: 2
                                        color: modelData.name === page.latest ? page.accent : page.fg
                                        opacity: here ? 0.95 : 0.35
                                    }
                                }
                            }
                        }
                        Row {
                            width: parent.width
                            Text { width: parent.width / 2; text: "resets in 4 h 8 min"; color: page.tint(0.6); font.pixelSize: 8 }
                            Text { width: parent.width / 2; text: "resets in 2 days"; color: page.tint(0.6); font.pixelSize: 8 }
                        }
                    }
                }
            }

            Choice {
                Layout.fillWidth: true
                Layout.preferredWidth: 1
                Layout.alignment: Qt.AlignTop
                title: "Every account in a list"
                hint: "Drag the card taller to see the list. Too short, and it scrolls like the first."
                chosen: !page.cfg_pages
                onPicked: page.cfg_pages = false
                MiniCard {
                    Column {
                        width: parent.width
                        spacing: 6
                        MiniTop { width: parent.width; acct: page.head }
                        Rectangle { width: parent.width; height: 1; color: page.tint(0.16) }
                        Repeater {
                            model: page.sample
                            Row {
                                required property var modelData
                                width: parent.width
                                height: 11
                                spacing: 5
                                Rectangle {
                                    anchors.verticalCenter: parent.verticalCenter
                                    width: 4; height: 4; radius: 2
                                    color: modelData.running ? "#30D158" : "transparent"
                                    border.width: modelData.running ? 0 : 1
                                    border.color: page.tint(0.3)
                                }
                                Text {
                                    width: parent.width * 0.38
                                    anchors.verticalCenter: parent.verticalCenter
                                    text: modelData.name
                                    elide: Text.ElideRight
                                    color: modelData.name === page.head.name ? page.fg : page.tint(0.75)
                                    font.pixelSize: 8
                                    font.weight: modelData.name === page.head.name ? Font.DemiBold : Font.Normal
                                }
                                Text {
                                    width: 22
                                    anchors.verticalCenter: parent.verticalCenter
                                    readonly property int p: page.used(modelData, "five_hour")
                                    text: p < 0 ? "–" : p + "%"
                                    horizontalAlignment: Text.AlignRight
                                    color: page.tint(0.75)
                                    font.pixelSize: 8
                                }
                                Bar {
                                    anchors.verticalCenter: parent.verticalCenter
                                    width: parent.width * 0.62 - 44
                                    pct: Math.max(0, page.used(modelData, "seven_day"))
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    // --------------------------------------------------------------- account

    SettingsGroup {
        visible: page.several || page.cfg_account !== ""
        RowLayout {
            Layout.fillWidth: true
            QQC2.Label { text: "Account on top"; font.weight: Font.DemiBold }
            Item { Layout.fillWidth: true }
            QQC2.Label {
                text: "Scrolling the card picks one here too"
                font: Kirigami.Theme.smallFont
                opacity: 0.6
            }
        }
        Flow {
            id: tiles
            Layout.fillWidth: true
            spacing: Kirigami.Units.smallSpacing
            readonly property int perRow: Math.max(2, Math.floor((width + spacing) / (Kirigami.Units.gridUnit * 9)))
            readonly property real tileW: (width - (perRow - 1) * spacing) / perRow

            Choice {
                width: tiles.tileW
                nameFirst: true
                title: "The one in use"
                hint: page.latest !== "" ? "now " + page.latest : "follows Claude Code"
                chosen: page.cfg_account === ""
                onPicked: page.cfg_account = ""
                Bars { width: parent.width; acct: page.live }
            }
            Repeater {
                model: page.accounts.concat(page.cfg_account !== "" && !page.accounts.some(a => a.name === page.cfg_account)
                                            ? [{ name: page.cfg_account, gone: true }] : [])
                Choice {
                    id: tile
                    required property var modelData
                    width: tiles.tileW
                    nameFirst: true
                    title: modelData.name
                    hint: modelData.gone ? "not in cca any more" : ""
                    chosen: page.cfg_account === modelData.name
                    onPicked: page.cfg_account = modelData.name
                    Bars { width: parent.width; acct: tile.modelData }
                }
            }
        }
    }

    // ---------------------------------------------------------------- colours

    SettingsGroup {
        SettingRow {
            title: "Warning colours"
            hint: "Colour the bar as a limit gets close"
            QQC2.Switch { checked: page.cfg_warnColours; onToggled: page.cfg_warnColours = checked }
        }
        Kirigami.Separator { Layout.fillWidth: true }
        SettingRow {
            title: "Orange from"
            enabled: page.cfg_warnColours
            QQC2.SpinBox {
                from: 10; to: page.cfg_alertAt - 1; stepSize: 5; value: page.cfg_warnAt
                textFromValue: v => v + " %"
                valueFromText: t => parseInt(t)
                onValueModified: page.cfg_warnAt = value
            }
        }
        Kirigami.Separator { Layout.fillWidth: true }
        SettingRow {
            title: "Red from"
            enabled: page.cfg_warnColours
            QQC2.SpinBox {
                from: page.cfg_warnAt + 1; to: 100; stepSize: 5; value: page.cfg_alertAt
                textFromValue: v => v + " %"
                valueFromText: t => parseInt(t)
                onValueModified: page.cfg_alertAt = value
            }
        }
    }
    Item { Layout.fillHeight: true }
}
