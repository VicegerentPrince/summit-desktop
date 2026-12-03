/*
    Claude plan usage: the 5-hour and weekly windows, or one alone on a plan without the other.

    The numbers come from ~/.cache/summit/claude-usage.json, which the Claude Code status line
    script (~/.claude/statusline.sh) writes from the data Claude Code hands it. This widget
    reads that file every half minute. It makes no network requests and reads no credentials.

    With cca (several Claude accounts, github.com/VicegerentPrince/claude-code-accounts) each account
    keeps its own file, and `cca usage --json` hands the card all of them: the card then shows the
    account used last (or the one picked in its settings, or clicked in its list), and a taller
    card lists every account below.
*/
import QtQuick
import QtQuick.Layouts
import org.kde.plasma.plasmoid
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.plasma5support as P5Support
import org.kde.kirigami as Kirigami
import "components"

PlasmoidItem {
    id: root

    Plasmoid.backgroundHints: PlasmaCore.Types.NoBackground
    preferredRepresentation: fullRepresentation

    width: 368
    height: 144

    // Inter Display ships inside the widget (contents/fonts), so the card looks the same everywhere
    FontLoader { id: interLight; source: Qt.resolvedUrl("../fonts/InterDisplay-ExtraLight.ttf") }
    FontLoader { id: interMedium; source: Qt.resolvedUrl("../fonts/InterDisplay-Medium.ttf") }
    readonly property string face: interMedium.status === FontLoader.Ready ? interMedium.font.family : "Inter Display"
    // With cca: `cca usage --json`, but only when an account's figures changed (one `find`) or
    // the last answer is 5 minutes old; otherwise the answer kept from last time. An idle poll
    // costs a few milliseconds. Without cca: the status line's file, as it always was.
    readonly property string command: "c=$(command -v cca || echo \"$HOME/.local/bin/cca\"); "
        + "f=\"${XDG_CACHE_HOME:-$HOME/.cache}/summit/claude-usage.json\"; "
        + "if [ -x \"$c\" ]; then "
        +   "k=\"${XDG_RUNTIME_DIR:-/tmp}/summit-claude-card-$(id -u).json\"; "
        +   "a=\"${CCA_HOME:-$HOME/.claude-accounts}\"; "
        +   "if [ -s \"$k\" ] && [ $(( $(date +%s) - $(stat -c %Y \"$k\") )) -lt 300 ] && "
        +     "[ -z \"$(find \"$f\" \"$a/config.json\" \"$a\"/accounts/*/cache -name '*.json' -newer \"$k\" 2>/dev/null | head -n 1)\" ]; "
        +   "then cat \"$k\"; exit 0; fi; "
        +   "\"$c\" usage --json > \"$k.$$\" 2>/dev/null && mv -f \"$k.$$\" \"$k\" && cat \"$k\" && exit 0; "
        +   "rm -f \"$k.$$\"; "
        + "fi; "
        + "cat \"$f\" 2>/dev/null || echo MISSING"
    property bool connected: true

    property int fiveHour: -1
    property real fiveHourReset: 0
    property int week: -1
    property real weekReset: 0
    property real nowSec: Date.now() / 1000
    // The plan has no such limit: the file holds null for that window and the other fills the card.
    property bool noFiveHour: false
    property bool noWeek: false
    property bool loaded: false     // the first reading sets the layout without moving it

    // cca's accounts ([] without cca): {name, email, running, updated, five_hour, seven_day},
    // a window being {used, left, resets} or null
    property var accounts: []
    property string latest: ""      // the account whose status line reported last
    property string focusName: ""   // the account the top of the card shows
    property var last: null         // the last reading, so a click can show another account at once
    readonly property bool several: accounts.length > 1
    // one account at a time, scroll for the next (the default); or every account in a list
    // (a list on a card too short for two rows falls back to scrolling, so no account is ever out of reach)
    property bool roomForList: false
    readonly property bool paging: several && (Plasmoid.configuration.pages || !roomForList)
    property int slideDir: 0        // which way the last scroll went, for the slide
    property real shift: 0          // -1…1 while a new account slides in
    readonly property string pinned: Plasmoid.configuration.account
    onPinnedChanged: if (last) root.read(last)

    readonly property string waiting: !connected ? "Not connected yet: right-click › Configure › Setup"
        : several ? "no reply seen on this account yet" : "waiting for Claude Code"
    readonly property color warn: "#FF9F0A"
    readonly property color bad: "#FF453A"

    MacOSColors {
        id: colors
        styleMode: Plasmoid.configuration.styleMode
        appearance: Plasmoid.configuration.appearance
    }

    P5Support.DataSource {
        id: reader
        engine: "executable"
        connectedSources: [root.command]
        interval: 30000
        onNewData: (source, data) => {
            root.nowSec = Date.now() / 1000
            const text = (data["stdout"] || "").trim()
            root.connected = text !== "MISSING"
            if (text !== "" && text !== "MISSING") {
                try { root.read(JSON.parse(text)) } catch (e) { }
            }
            root.loaded = true
        }
    }

    // cca's windows say "resets", the status line's file "resets_at"
    function win(w) { return w ? { used: w.used, resets_at: w.resets || w.resets_at || 0 } : null }
    function read(j) {
        root.last = j
        let five = j.five_hour, week = j.seven_day
        if (Array.isArray(j.accounts)) {
            root.accounts = j.accounts
            root.latest = j.latest || ""
            const byName = n => j.accounts.find(a => a.name === n)
            const row = byName(root.pinned) || byName(root.latest) || j.accounts[0]
            root.focusName = row ? row.name : ""
            five = row ? win(row.five_hour) : null
            week = row ? win(row.seven_day) : null
        } else {
            root.accounts = []
            root.focusName = ""
        }
        root.noFiveHour = !five && !!week
        root.noWeek = !week && !!five
        // a window the plan lost keeps its last figures while its column fades out
        if (!root.noFiveHour) {
            root.fiveHour = five ? Math.round(five.used) : -1
            root.fiveHourReset = five ? Number(five.resets_at) : 0
        }
        if (!root.noWeek) {
            root.week = week ? Math.round(week.used) : -1
            root.weekReset = week ? Number(week.resets_at) : 0
        }
    }
    // click an account to keep it on top; click it again to follow the one in use
    function pick(name) { Plasmoid.configuration.account = (root.pinned === name ? "" : name) }
    // the next or previous account; landing on the one in use follows it again
    function step(dir) {
        const names = root.accounts.map(a => a.name)
        if (names.length < 2) return
        const next = names[(names.indexOf(root.focusName) + dir + names.length) % names.length]
        root.slideDir = dir
        Plasmoid.configuration.account = (next === root.latest ? "" : next)
    }
    function show(name) {
        if (name === root.focusName) return
        root.slideDir = root.accounts.findIndex(a => a.name === name) > root.accounts.findIndex(a => a.name === root.focusName) ? 1 : -1
        Plasmoid.configuration.account = (name === root.latest ? "" : name)
    }
    onFocusNameChanged: {
        if (root.slideDir !== 0 && root.loaded) { slideIn.from = root.slideDir; slideIn.restart() }
        root.slideDir = 0
    }
    NumberAnimation { id: slideIn; target: root; property: "shift"; to: 0; duration: Kirigami.Units.longDuration * 1.6; easing.type: Easing.OutCubic }

    // A window that has already reset reads as empty until Claude Code reports again.
    function shown(pct, reset) { return pct < 0 ? -1 : (reset > 0 && root.nowSec >= reset ? 0 : pct) }
    function until(reset, roomy) {
        if (reset <= 0) return ""
        const s = reset - root.nowSec
        if (s <= 0) return "window has reset"
        const time = Qt.formatDateTime(new Date(reset * 1000), Qt.locale().timeFormat(Locale.ShortFormat))
        if (s >= 172800) return "resets " + Qt.formatDateTime(new Date(reset * 1000), "dddd") + (roomy ? ", " + time : "")
        if (s >= 86400) return "resets tomorrow, " + time
        const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60)
        return h > 0 ? "resets in " + h + " h " + m + " min" : "resets in " + Math.max(1, m) + " min"
    }
    function tone(pct) {
        const c = Plasmoid.configuration
        if (!c.warnColours) return colors.foreground
        return pct >= c.alertAt ? root.bad : (pct >= c.warnAt ? root.warn : colors.foreground)
    }

    fullRepresentation: Item {
        id: full

        Layout.preferredWidth: full.width > 0 ? full.width : 368
        Layout.preferredHeight: full.height > 0 ? full.height : 144
        Layout.minimumWidth: 288
        Layout.minimumHeight: 112

        readonly property real u: Math.min(height / 144, width / 368)   // a taller card keeps this from its width
        readonly property real pad: Math.round(20 * u)
        readonly property real small: Math.max(10, Math.round(12 * u))
        readonly property real big: Math.round(34 * u)

        // How far the card has gone over to one window: 0 is two columns, 1 that window alone.
        property real fiveOnly: root.noWeek ? 1 : 0
        property real weekOnly: root.noFiveHour ? 1 : 0
        // the column that leaves is gone before the other one slides over it
        readonly property real fiveShown: 1 - Math.min(1, weekOnly * 2.5)
        readonly property real weekShown: 1 - Math.min(1, fiveOnly * 2.5)
        Behavior on fiveOnly {
            enabled: root.loaded
            NumberAnimation { duration: Kirigami.Units.veryLongDuration * 0.75; easing.type: Easing.OutCubic }
        }
        Behavior on weekOnly {
            enabled: root.loaded
            NumberAnimation { duration: Kirigami.Units.veryLongDuration * 0.75; easing.type: Easing.OutCubic }
        }

        LiquidGlass {
            anchors.fill: parent
            radius: Plasmoid.configuration.cornerRadius
            roundness: Plasmoid.configuration.roundnessX10 / 10
            refractThickness: Plasmoid.configuration.refractThickness
            refractIOR: Plasmoid.configuration.refractIORx100 / 100
            refractScale: Plasmoid.configuration.refractScale
            tint: colors.glassTint
            tintAlpha: Plasmoid.configuration.tintAlphaPct / 100
            chromaStrength: Plasmoid.configuration.chromaStrengthPct / 100
            specStrength: Plasmoid.configuration.specStrengthPct / 100
            blurRadius: Plasmoid.configuration.blurRadiusPx
            realtimeRefraction: Plasmoid.configuration.realtimeRefraction
            fallbackOpacity: colors.glassFallbackOpacity
            solidMode: colors.isSolid
            solidColor: colors.solidBackground
        }

        component Window: Item {
            id: w
            property string label
            property int pct: -1

            Column {
                anchors.left: parent.left
                anchors.right: parent.right
                spacing: 0

                Text {
                    width: parent.width
                    elide: Text.ElideRight
                    text: w.label
                    color: colors.foreground
                    opacity: 0.62
                    font.family: root.face
                    font.pixelSize: full.small
                    font.weight: Font.Medium
                }
                Row {
                    spacing: Math.round(3 * full.u)
                    SwapText {
                        id: figure
                        text: w.pct < 0 ? "–" : w.pct.toString()
                        color: colors.foreground
                        font.family: root.face
                        font.pixelSize: full.big
                        font.weight: Font.ExtraLight
                        font.features: { "tnum": 1 }
                    }
                    Text {
                        visible: w.pct >= 0
                        text: "%"
                        color: colors.foreground
                        opacity: 0.62
                        font.family: root.face
                        font.pixelSize: Math.round(full.big * 0.42)
                        font.weight: Font.Medium
                        anchors.baseline: figure.baseline
                    }
                }
                Item { width: 1; height: Math.round(6 * full.u) }
                Rectangle {
                    width: parent.width
                    height: Math.max(3, Math.round(4 * full.u))
                    radius: height / 2
                    color: Qt.rgba(colors.foreground.r, colors.foreground.g, colors.foreground.b, 0.2)
                    Rectangle {
                        // moves with the figure; when the column changes width it simply keeps its share
                        property real share: Math.max(0, Math.min(1, w.pct / 100))
                        visible: w.pct > 0
                        width: Math.max(parent.height, Math.round(parent.width * share))
                        height: parent.height
                        radius: height / 2
                        color: root.tone(w.pct)
                        Behavior on share { NumberAnimation { duration: Kirigami.Units.veryLongDuration; easing.type: Easing.OutCubic } }
                        Behavior on color { ColorAnimation { duration: Kirigami.Units.veryLongDuration } }
                    }
                }
            }
        }

        Item {
            id: cols
            opacity: 1 - Math.abs(root.shift) * 0.85
            transform: Translate { x: root.shift * 28 * full.u }
            anchors.top: parent.top
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.margins: full.pad
            anchors.topMargin: Math.round(15 * full.u)
            height: Math.round(70 * full.u)

            readonly property real gap: Math.round(28 * full.u)
            readonly property real half: (width - gap) / 2

            Window {
                width: Math.round(cols.half + (cols.width - cols.half) * full.fiveOnly)
                height: parent.height
                opacity: full.fiveShown
                visible: opacity > 0
                label: (root.several ? root.focusName : "Claude") + " · 5-hour"
                pct: root.shown(root.fiveHour, root.fiveHourReset)
            }
            Window {
                x: Math.round((cols.half + cols.gap) * (1 - full.weekOnly))
                width: Math.round(cols.half + (cols.width - cols.half) * full.weekOnly)
                height: parent.height
                opacity: full.weekShown
                visible: opacity > 0
                label: (root.several ? root.focusName : "Claude") + " · week"
                pct: root.shown(root.week, root.weekReset)
            }
        }

        // the card as it always was; a taller card lists every account below it
        Item {
            id: top
            anchors.top: parent.top
            anchors.left: parent.left
            anchors.right: parent.right
            height: Math.round(144 * full.u)
        }

        Item {
            id: divider
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.bottom: footer.top
            anchors.leftMargin: full.pad
            anchors.rightMargin: full.pad
            anchors.bottomMargin: Math.round(10 * full.u)
            height: 1
            readonly property real hole: root.paging ? dots.width + Math.round(16 * full.u) : 0
            Rectangle {
                width: (parent.width - divider.hole) / 2
                height: 1
                color: Qt.rgba(colors.foreground.r, colors.foreground.g, colors.foreground.b, 0.16)
            }
            Rectangle {
                anchors.right: parent.right
                width: (parent.width - divider.hole) / 2
                height: 1
                color: Qt.rgba(colors.foreground.r, colors.foreground.g, colors.foreground.b, 0.16)
            }
            // one dot per account: the one shown is long, the one in use is in the accent colour
            Row {
                id: dots
                visible: root.paging
                anchors.centerIn: parent
                spacing: Math.round(5 * full.u)
                Repeater {
                    model: root.paging ? root.accounts : []
                    delegate: Rectangle {
                        required property var modelData
                        readonly property bool here: modelData.name === root.focusName
                        width: here ? Math.round(14 * full.u) : Math.round(5 * full.u)
                        height: Math.round(5 * full.u)
                        radius: height / 2
                        anchors.verticalCenter: parent.verticalCenter
                        color: modelData.name === root.latest ? Kirigami.Theme.highlightColor : colors.foreground
                        opacity: here ? 0.95 : (dotHit.containsMouse ? 0.7 : 0.35)
                        Behavior on width { NumberAnimation { duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }
                        MouseArea {
                            id: dotHit
                            anchors.centerIn: parent
                            width: parent.width + Math.round(5 * full.u)
                            height: Math.round(18 * full.u)
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: root.show(parent.modelData.name)
                        }
                    }
                }
            }
        }

        // scroll (sideways, or the wheel) over the card for the next account
        MouseArea {
            anchors.fill: top
            enabled: root.paging
            acceptedButtons: Qt.NoButton
            z: 1
            property real acc: 0
            property double lastStep: 0
            onWheel: wheel => {
                const d = Math.abs(wheel.angleDelta.x) > Math.abs(wheel.angleDelta.y) ? -wheel.angleDelta.x : -wheel.angleDelta.y
                acc += d
                if (Math.abs(acc) >= 120 && Date.now() - lastStep > 220) {
                    root.step(acc > 0 ? 1 : -1)
                    acc = 0
                    lastStep = Date.now()
                } else if (Math.abs(acc) >= 120) {
                    acc = 0
                }
            }
        }

        Item {
            id: footer
            opacity: 1 - Math.abs(root.shift) * 0.85
            transform: Translate { x: root.shift * 28 * full.u }
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.bottom: top.bottom
            anchors.leftMargin: full.pad
            anchors.rightMargin: full.pad
            anchors.bottomMargin: Math.round(16 * full.u)
            height: Math.round(16 * full.u)

            // a window alone may use the width the "no … limit" note leaves free
            readonly property real extra: footer.width - cols.half - absent.implicitWidth - cols.gap

            component Note: Text {
                elide: Text.ElideRight
                color: colors.foreground
                font.family: root.face
                font.pixelSize: full.small
                font.weight: Font.Medium
                font.features: { "tnum": 1 }
                anchors.verticalCenter: parent.verticalCenter
            }
            Note {
                width: root.connected ? cols.half + footer.extra * full.fiveOnly : footer.width
                opacity: 0.8 * full.fiveShown
                visible: opacity > 0
                text: root.fiveHour < 0 ? root.waiting : root.until(root.fiveHourReset)
            }
            Note {
                x: Math.round((cols.half + cols.gap) * (1 - full.weekOnly))
                width: cols.half + footer.extra * full.weekOnly
                opacity: 0.8 * full.weekShown
                visible: root.connected && opacity > 0
                text: root.week < 0 ? "" : root.until(root.weekReset, root.noFiveHour)
            }
            // says which limit is missing, so one figure on the card does not read as a fault
            Note {
                id: absent
                anchors.right: parent.right
                opacity: 0.62 * Math.max(full.fiveOnly, full.weekOnly)
                visible: opacity > 0
                text: full.fiveOnly > 0 ? "no weekly limit" : "no 5-hour limit"
            }
        }

        // Every account cca knows, in cca's order: the 5-hour and weekly figures, a dot for one
        // with Claude running. Click one to keep it on top; click it again to follow the one in use.
        Binding { target: root; property: "roomForList"; value: list.fit >= 2 }
        Item {
            id: list
            visible: root.several && !root.paging && fit > 0
            anchors.top: top.bottom
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            anchors.leftMargin: Math.round(full.pad * 0.6)
            anchors.rightMargin: Math.round(full.pad * 0.6)
            anchors.bottomMargin: Math.round(full.pad * 0.6)

            readonly property real rowH: Math.round(26 * full.u)
            readonly property real inset: full.pad - Math.round(full.pad * 0.6)
            readonly property int fit: Math.floor(height / rowH) - 1   // the header takes a row
            // rows that fit; when some don't, the last line says how many and how to see them
            readonly property int shownRows: root.accounts.length <= fit ? root.accounts.length : Math.max(0, fit - 1)
            readonly property int hidden: root.accounts.length - shownRows

            component Cell: Text {
                color: colors.foreground
                font.family: root.face
                font.pixelSize: full.small
                font.weight: Font.Medium
                font.features: { "tnum": 1 }
                Layout.alignment: Qt.AlignVCenter
            }

            Column {
                anchors.fill: parent

                RowLayout {
                    x: list.inset
                    width: parent.width - 2 * list.inset
                    height: list.rowH
                    spacing: Math.round(8 * full.u)
                    Item { Layout.preferredWidth: Math.round(6 * full.u) }
                    Cell { Layout.fillWidth: true; text: "accounts"; opacity: 0.55 }
                    Cell { Layout.preferredWidth: Math.round(44 * full.u); horizontalAlignment: Text.AlignRight; text: "5-hour"; opacity: 0.55 }
                    Cell { Layout.preferredWidth: Math.round(108 * full.u); horizontalAlignment: Text.AlignRight; text: "week"; opacity: 0.55 }
                }

                Repeater {
                    model: list.shownRows
                    delegate: Item {
                        id: row
                        required property int index
                        readonly property var a: root.accounts[index] || {}
                        readonly property bool focused: a.name === root.focusName
                        readonly property int five: a.five_hour ? root.shown(a.five_hour.used, a.five_hour.resets || 0) : -1
                        readonly property int week: a.seven_day ? root.shown(a.seven_day.used, a.seven_day.resets || 0) : -1
                        width: list.width
                        height: list.rowH

                        Rectangle {
                            anchors.fill: parent
                            radius: Math.round(8 * full.u)
                            color: Qt.rgba(colors.foreground.r, colors.foreground.g, colors.foreground.b,
                                           hover.containsMouse ? 0.12 : row.focused ? 0.07 : 0)
                            Behavior on color { ColorAnimation { duration: Kirigami.Units.shortDuration } }
                        }
                        MouseArea {
                            id: hover
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: root.pick(row.a.name)
                        }
                        RowLayout {
                            x: list.inset
                            width: parent.width - 2 * list.inset
                            height: parent.height
                            spacing: Math.round(8 * full.u)

                            Rectangle {   // Claude is running on this account
                                Layout.preferredWidth: Math.round(6 * full.u)
                                Layout.preferredHeight: Layout.preferredWidth
                                Layout.alignment: Qt.AlignVCenter
                                radius: width / 2
                                color: Kirigami.Theme.highlightColor
                                opacity: (row.a.running || 0) > 0 ? 1 : 0
                            }
                            Cell {
                                Layout.fillWidth: true
                                elide: Text.ElideRight
                                text: row.a.name || ""
                                font.weight: row.focused ? Font.DemiBold : Font.Medium
                                opacity: row.focused ? 1 : 0.82
                            }
                            Cell {
                                Layout.preferredWidth: Math.round(44 * full.u)
                                horizontalAlignment: Text.AlignRight
                                text: row.five < 0 ? "–" : row.five + "%"
                                color: row.five < 0 ? colors.foreground : root.tone(row.five)
                                opacity: row.five < 0 ? 0.4 : 0.9
                            }
                            Rectangle {   // the weekly limit, the one that runs out
                                Layout.preferredWidth: Math.round(64 * full.u)
                                Layout.preferredHeight: Math.max(3, Math.round(4 * full.u))
                                Layout.alignment: Qt.AlignVCenter
                                radius: height / 2
                                color: Qt.rgba(colors.foreground.r, colors.foreground.g, colors.foreground.b, 0.2)
                                Rectangle {
                                    property real share: Math.max(0, Math.min(1, row.week / 100))
                                    visible: row.week > 0
                                    width: Math.max(parent.height, Math.round(parent.width * share))
                                    height: parent.height
                                    radius: height / 2
                                    color: root.tone(row.week)
                                    Behavior on share { NumberAnimation { duration: Kirigami.Units.veryLongDuration; easing.type: Easing.OutCubic } }
                                }
                            }
                            Cell {
                                Layout.preferredWidth: Math.round(36 * full.u)
                                horizontalAlignment: Text.AlignRight
                                text: row.week < 0 ? "–" : row.week + "%"
                                opacity: row.week < 0 ? 0.4 : 0.9
                            }
                        }
                    }
                }

                Text {
                    visible: list.hidden > 0
                    x: list.inset
                    width: parent.width - 2 * list.inset
                    height: list.rowH
                    verticalAlignment: Text.AlignVCenter
                    elide: Text.ElideRight
                    text: list.hidden + " more: drag the card taller to see them"
                    color: colors.foreground
                    opacity: 0.55
                    font.family: root.face
                    font.pixelSize: full.small
                }
            }
        }
    }
}
