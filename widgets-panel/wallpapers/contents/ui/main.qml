/*
    Wallpapers: a gallery in a panel popup, or a glass card on the desktop (card/Card.qml).

      Library ..... ~/Pictures/Wallpapers. Click a picture to use it (desktop and lock screen).
      Discover .... pictures from Wallhaven, by topic or search, loaded as you scroll; then from Alpha
                    Coders, if you add your own key in the settings. Click one and it is downloaded at a
                    size that suits your screens, added to the library and used.

      scroll on the panel icon ... next / previous without opening anything
      middle-click the icon ...... a random one

    The popup is its own frameless window (gallery/Popup.qml): that is what lets it be a shape of glass,
    with no frost behind it, and play its way out before it closes.

    Files and wallpaper switching are done by `wall` (contents/code/wall, also usable from a terminal).
    Network use: only while the Discover tab is open (search results and their thumbnails),
    and when a picture is downloaded.
*/
import QtQuick
import QtCore
import Qt.labs.folderlistmodel
import org.kde.plasma.plasmoid
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.plasma5support as P5Support
import org.kde.kirigami as Kirigami
import "components"     // the desktop card's glass and Inter Display, added by widgets/assemble.sh
import "parts"          // and Summit's shared parts (the card's glyph)
import "gallery"
import "card"

PlasmoidItem {
    id: root

    readonly property string home: StandardPaths.writableLocation(StandardPaths.HomeLocation).toString().replace(/^file:\/\//, "")
    readonly property string wallScript: decodeURIComponent(Qt.resolvedUrl("../code/wall").toString().replace(/^file:\/\//, ""))
    readonly property string wall: "python3 " + quote(wallScript)
    readonly property string libraryPath: home + "/Pictures/Wallpapers"
    readonly property url library: "file://" + libraryPath
    readonly property string thumbs: StandardPaths.writableLocation(StandardPaths.GenericCacheLocation) + "/summit/wallpapers/"

    property string current: ""
    property string previous: ""     // what was on before the last change, for Undo
    property var busy: ({})          // pictures being downloaded, by the name they will have in the library
    property int tab: 0              // 0 library, 1 discover
    property bool open: false
    property string toastText: ""
    property bool toastUndo: false
    readonly property int galleryStyle: Plasmoid.configuration.galleryStyle

    // The resolution pictures are asked for, from `wall size`, which reads the real screen modes. Qt
    // cannot be asked: with a fractional scale it reports 2 for 1.9, so a 3840×2160 panel read as
    // 4042×2274 and every true 4K picture was filtered out.
    property size wanted: Qt.size(3840, 2160)
    // ...and the largest screen itself, which can be smaller: Discover goes down to about that
    property size screenSize: wanted

    readonly property string alphaKey: (Plasmoid.configuration.alphaCodersKey || "").trim()

    readonly property alias files: filesModel
    readonly property alias results: discoverStore.results
    readonly property alias discover: discoverStore

    Plasmoid.icon: "viewimage-symbolic"
    Plasmoid.status: open ? PlasmaCore.Types.RequiresAttentionStatus : PlasmaCore.Types.ActiveStatus
    toolTipMainText: "Wallpapers"
    toolTipSubText: "Click for the gallery · scroll to cycle · middle-click for a random one"
    activationTogglesExpanded: false
    // In a panel: the icon, and the gallery is its popup (gallery/Popup.qml). On the desktop: the card,
    // with its own popup. Outside the desktop the full representation stays empty, so a panel or the
    // system tray never builds the card.
    readonly property bool onDesktop: Plasmoid.formFactor === PlasmaCore.Types.Planar
    Plasmoid.backgroundHints: onDesktop ? PlasmaCore.Types.NoBackground : PlasmaCore.Types.DefaultBackground
    preferredRepresentation: onDesktop ? fullRepresentation : compactRepresentation
    fullRepresentation: onDesktop ? deskCard : nothing
    Component { id: deskCard; Card { app: root } }
    Component { id: nothing; Item {} }
    // Plasma expands a widget whenever its shortcut is pressed. In a panel the gallery is the popup, so
    // fold back at once: before Plasma's own (empty) popup can show beside it, and so the icon keeps
    // its tooltip.
    onExpandedChanged: if (root.expanded && !root.onDesktop) root.expanded = false

    Connections {
        target: Plasmoid
        function onActivated() { root.open = !root.open }
    }

    function quote(s) { return "'" + String(s).replace(/'/g, "'\\''") + "'" }
    // a path as an address: a # or a % in a name stays part of the name ("Nature #12.jpg")
    function fileUrl(path) { return "file://" + encodeURI(path).replace(/#/g, "%23").replace(/\?/g, "%3F") }

    // One-shot commands. Each run takes the lowest number its command is not using, so identical
    // commands in flight stay distinct and each one really runs. A number is free again a second after
    // its run ends: for a few milliseconds the engine would hand back the old output instead of running
    // it. Numbers are reused because a DataSource never forgets a name, and a new one per run made
    // plasmashell slower by the hour.
    property var runs: ({})          // source name: true while it runs, then when it ended
    function run(args, tag) {
        const base = wall + " " + args + " #" + tag + ":", now = Date.now()
        let n = 0
        while (runs[base + n] === true || now - (runs[base + n] || 0) < 1000) n++
        runs[base + n] = true
        runner.connectSource(base + n)
    }
    P5Support.DataSource {
        id: runner
        engine: "executable"
        connectedSources: []
        onNewData: (source, data) => {
            disconnectSource(source)
            root.runs[source] = Date.now()
            const tag = source.replace(/^.*#([\w.-]+):\d+$/, "$1")
            const out = (data["stdout"] || "").trim()
            const ok = data["exit code"] === 0
            if (data["exit code"] === 3) root.tell("Previews and the accent need Python Pillow (python3-pillow)", false)
            if (tag.startsWith("get.")) {
                const b = Object.assign({}, root.busy); delete b[tag.slice(4)]; root.busy = b
                const last = out.split("\n").pop()
                if (ok && last.startsWith("/")) root.changed(last)
                else root.tell("Could not download that one", false)
            } else if (tag === "size") {
                // "3840x2160 (largest screen 2560x1440)"; the second is missing when it could not be read
                const s = (out.match(/\d+x\d+/g) || []).map(x => x.split("x").map(Number))
                if (ok && s.length > 0) {
                    root.wanted = Qt.size(s[0][0], s[0][1])
                    const own = s.length > 1 ? s[1] : s[0]
                    root.screenSize = Qt.size(own[0], own[1])
                }
            } else if (tag === "accentstatus") {
                const on = out === "on"
                if (Plasmoid.configuration.matchAccent !== on) Plasmoid.configuration.matchAccent = on
                root.accentSynced = true
            } else if (tag === "froststatus") {
                const on = out === "on"
                if (Plasmoid.configuration.frostOtherScreens !== on) Plasmoid.configuration.frostOtherScreens = on
                root.frostSynced = true
            } else if (tag === "thumbs") {
                root.readSizes(out)
            } else if (tag === "current") {
                // what Plasma shows. While a switch of ours is under way, that is about to change again
                if (ok && !root.switching()) root.current = out
            } else if (tag === "accent" || tag === "frost") {
                // nothing to show
            } else if (ok && out.length > 0) {
                root.changed(out.split("\n").pop())
            }
        }
    }

    // A switch this widget started is still running: what the desktop shows is about to change again.
    function switching() {
        for (const k in runs) if (runs[k] === true && / #(set|step|random|get\.[\w-]+):\d+$/.test(k)) return true
        return false
    }

    function tell(text, undoable) {
        toastText = text
        toastUndo = undoable
        toastTimer.restart()
    }
    Timer { id: toastTimer; interval: 6000; onTriggered: root.toastText = "" }

    // the wallpaper really changed: remember the last one, so the change can be taken back
    function changed(path) {
        if (path === current) return
        previous = current                  // "" after a plain colour: there is no picture to go back to
        current = path
        tell("Wallpaper changed", previous !== "")
    }
    function use(path) {
        if (path === current) return
        changed(path)
        run("set " + quote(path), "set")
    }
    // FILE: its name in the library, without .jpg; ASK: what `wall add` needs to fetch it
    function get(file, ask) {
        if (busy[file]) return
        const b = Object.assign({}, busy); b[file] = true; busy = b
        run("add --use " + quote(ask), "get." + file)
    }
    function openSettings() {
        open = false
        Plasmoid.internalAction("configure").trigger()
    }
    function undo() {
        const back = previous
        if (back === "") return
        previous = ""
        toastText = ""
        current = back
        run("set " + quote(back), "set")
    }

    // The accent setting lives in wall (it also works from a terminal); the checkbox mirrors it.
    property bool accentSynced: false
    readonly property bool matchAccent: Plasmoid.configuration.matchAccent
    onMatchAccentChanged: if (accentSynced) run(matchAccent ? "accent on" : "accent off", "accent")
    // The frosted copy on other screens works the same way.
    property bool frostSynced: false
    readonly property bool frostOtherScreens: Plasmoid.configuration.frostOtherScreens
    onFrostOtherScreensChanged: if (frostSynced) run(frostOtherScreens ? "frost on" : "frost off", "frost")

    Component.onCompleted: {
        run("current", "current"); run("size", "size")
        run("accent status", "accentstatus"); run("frost status", "froststatus")
    }
    // the screens are read again too: a 4K monitor may have been plugged in since
    onOpenChanged: if (open) { run("current", "current"); run("size", "size"); run("thumbs --sizes", "thumbs") } else toastText = ""

    FolderListModel {
        id: filesModel
        folder: root.library
        nameFilters: ["*.jpg", "*.jpeg", "*.png", "*.webp", "*.avif"]
        showDirs: false
        sortField: FolderListModel.Time     // newest first: what you just added is at the top
    }
    // Thumbnails that exist so far. A card shows its thumbnail once `wall thumbs` has made it,
    // and the picture itself (decoded at thumbnail size) until then.
    FolderListModel {
        id: thumbFiles
        folder: root.thumbs
        nameFilters: ["*.jpg"]
        showDirs: false
        onCountChanged: root.thumbSetRevision++
    }
    property int thumbSetRevision: 0
    readonly property var thumbSet: {
        thumbSetRevision
        const set = {}
        for (let i = 0; i < thumbFiles.count; i++) set[thumbFiles.get(i, "fileBaseName")] = true
        return set
    }
    // how large the pictures in the library are, by file name: `wall thumbs --sizes`, read as the gallery opens
    property var sizes: ({})
    function readSizes(out) {
        const all = Object.assign({}, sizes)
        for (const line of out.split("\n")) {
            const m = /^(\d+)x(\d+) (.+)$/.exec(line)
            if (m) all[m[3]] = m[1] + " × " + m[2]
        }
        sizes = all
    }
    function has(file) {   // is this picture already in the library?
        filesModel.count      // re-evaluate when the folder changes
        return filesModel.indexOf(root.library + "/" + file + ".jpg") >= 0
    }

    Discover { id: discoverStore; app: root }

    compactRepresentation: MouseArea {
        id: compact
        acceptedButtons: Qt.LeftButton | Qt.MiddleButton
        hoverEnabled: true
        property real wheelAcc: 0
        property bool wasOpen: false

        onPressed: wasOpen = root.open     // a click outside closes it first: this click must not reopen it
        onClicked: mouse => {
            if (mouse.button === Qt.MiddleButton) root.run("random", "random")
            else root.open = !wasOpen
        }
        onWheel: wheel => {
            wheelAcc += wheel.angleDelta.y
            if (Math.abs(wheelAcc) < 120 || throttle.running) return
            root.run(wheelAcc > 0 ? "prev" : "next", "step")
            wheelAcc = 0
            throttle.start()
        }
        Timer { id: throttle; interval: 250 }

        Rectangle {   // the icon sits in a drop of light while its popup is open
            anchors.centerIn: parent
            width: Math.min(parent.width, parent.height) + 8
            height: width
            radius: width / 2
            color: Qt.rgba(1, 1, 1, 0.14)
            opacity: root.open ? 1 : 0
            Behavior on opacity { NumberAnimation { duration: Kirigami.Units.shortDuration } }
        }
        Kirigami.Icon {
            anchors.fill: parent
            source: Plasmoid.icon
            active: compact.containsMouse
        }
        Popup { app: root; anchorItem: compact }
    }
}
