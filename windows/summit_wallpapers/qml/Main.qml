/*
    Summit Wallpapers for Windows: the gallery from the notification area.

    The Windows counterpart of the Plasma widget's main.qml. It holds the same state under the same names, so
    the gallery and its three looks (taken from the Plasma widget at build time) run unchanged:

      Library ..... the Wallpapers folder in Pictures. Click a picture to use it (desktop and lock screen).
      Discover .... pictures from Wallhaven, by topic or search, loaded as you scroll; then from Alpha Coders,
                    if you add your own key in Settings. Click one and it is downloaded at a size that suits
                    your screens, added to the library and used.

    Plasma's panel icon is the tray icon here (app.py: click, scroll, middle-click), its popup is Popup.qml,
    and `wall` runs on worker threads in this process (Backend.run) rather than as a separate command.
    Network use: only while Discover is open (search results and their thumbnails), when a picture is
    downloaded, for "Change automatically › New photos from Discover", and the daily update check.
*/
import QtQuick
import Qt.labs.folderlistmodel
import Summit.Native
import "gallery"

Item {
    id: root

    // "/C:/Users/…/Pictures/Wallpapers": the gallery prefixes paths with "file://", so they take this form
    readonly property string libraryPath: Backend.libraryPath
    readonly property url library: Backend.libraryUrl
    readonly property string thumbs: Backend.thumbsUrl

    property string current: ""
    property string previous: ""     // what was on before the last change, for Undo
    property var busy: ({})          // pictures being downloaded, by the name they will have in the library
    property int tab: 0              // 0 library, 1 discover
    property bool open: false
    property string toastText: ""
    property bool toastUndo: false
    readonly property int galleryStyle: Backend.galleryStyle
    // the resolution pictures are asked for: the largest screen in real pixels, never below 4K (`wall size`)
    property size wanted: Qt.size(3840, 2160)
    // ...and the largest screen itself, which can be smaller: Discover goes down to about that
    property size screenSize: wanted

    readonly property string alphaKey: Backend.alphaCodersKey
    function openSettings() { open = false; Backend.openSettings() }

    readonly property alias files: filesModel
    readonly property alias results: discoverStore.results
    readonly property alias discover: discoverStore

    // commands in flight, by tag: while a switch runs, what the desktop shows is about to change again
    property var inFlight: ({})
    function run(args, tag) {
        const argv = Array.isArray(args) ? args : String(args).split(" ").filter(a => a !== "")
        const f = Object.assign({}, inFlight); f[tag] = (f[tag] || 0) + 1; inFlight = f
        Backend.run(argv, tag)
    }
    function switching() {
        for (const k in inFlight) if (inFlight[k] > 0 && /^(set|step|random|auto|get\.[\w-]+)$/.test(k)) return true
        return false
    }

    Connections {
        target: Backend
        function onDone(tag, code, out, error) {
            const f = Object.assign({}, root.inFlight); f[tag] = Math.max(0, (f[tag] || 0) - 1); root.inFlight = f
            if (tag === "screen" || tag.startsWith("getscreen.")) {
                if (tag.startsWith("getscreen.")) { const b = Object.assign({}, root.busy); delete b[tag.slice(10)]; root.busy = b }
                root.tell(code === 0 ? "Wallpaper changed on screen " + (Backend.targetScreen + 1)
                                     : (error !== "" ? error : "Could not download that one"), false)
            } else if (tag.startsWith("get.")) {
                const b = Object.assign({}, root.busy); delete b[tag.slice(4)]; root.busy = b
                const last = out.split("\n").pop()
                if (code === 0 && last.startsWith("/")) root.changed(last)
                else root.tell("Could not download that one", false)
            } else if (tag === "size") {
                // "3840x2160 (largest screen 2560x1440)"; the second is missing when it could not be read
                const s = (out.match(/\d+x\d+/g) || []).map(x => x.split("x").map(Number))
                if (code === 0 && s.length > 0) {
                    root.wanted = Qt.size(s[0][0], s[0][1])
                    const own = s.length > 1 ? s[1] : s[0]
                    root.screenSize = Qt.size(own[0], own[1])
                }
            } else if (tag === "thumbs" || tag === "accent" || tag === "lock" || tag === "mark" || tag === "starter") {
                if (tag === "thumbs") root.readSizes(out)
                if (code !== 0 && error !== "") root.tell(error, false)
            } else if (code === 0 && out.length > 0) {
                const path = out.split("\n").pop()
                if (tag === "current") root.current = path
                else root.changed(path)
            } else if (code !== 0 && error !== "") {
                root.tell(error, false)
            }
        }
        // the wallpaper changed outside the gallery: Settings, the terminal, a schedule
        function onWallpaperChanged(path) {
            if (path === "" || path === root.current || root.switching()) return
            if (root.current !== "") root.previous = root.current
            root.current = path
        }
        function onToggleRequested() { root.open = !root.open }
        function onNotice(text) { root.tell(text, false) }
    }

    function tell(text, undoable) {
        toastText = text
        toastUndo = undoable
        toastTimer.restart()
    }
    Timer { id: toastTimer; interval: 6000; onTriggered: root.toastText = "" }

    // The gallery hands over its own file paths; kept in the /C:/… form throughout. Qt's folder model spells the drive
    // small (c:/…) and Windows large: taken for two pictures, Undo would lead to the one just picked.
    function urlPath(path) { return /^[A-Za-z]:/.test(path) ? "/" + path[0].toUpperCase() + path.slice(1) : path }
    // and as an address: a # or a % in a name stays part of the name ("Nature #12.jpg")
    function fileUrl(path) { return "file://" + encodeURI(path).replace(/#/g, "%23") }

    // the wallpaper really changed: remember the last one, so the change can be taken back
    function changed(path) {
        if (path === current) return
        if (current !== "") previous = current
        current = path
        tell("Wallpaper changed", true)
    }
    // With several screens, the bar above the gallery says where a click goes (Backend.targetScreen; -1: all).
    // A picture for another screen than the main one leaves the ring alone: the ring marks the main screen's.
    readonly property bool otherScreen: Backend.targetScreen > 0
    function screenArgs() { return Backend.targetScreen >= 0 ? ["--screen", String(Backend.targetScreen + 1)] : [] }
    function use(path) {
        const p = urlPath(path)
        if (otherScreen) { run(["set", p].concat(screenArgs()), "screen"); return }
        if (p === current) return
        changed(p)
        run(["set", p].concat(screenArgs()), "set")
    }
    // FILE: its name in the library, without .jpg; ASK: what `wall add` needs to fetch it
    function get(file, ask) {
        if (busy[file]) return
        const b = Object.assign({}, busy); b[file] = true; busy = b
        run(["add", "--use", ask].concat(screenArgs()), (otherScreen ? "getscreen." : "get.") + file)
    }
    function undo() {
        const back = previous
        if (back === "") return
        previous = ""
        toastText = ""
        current = back
        run(["set", back], "set")
    }

    property bool loaded: false
    Component.onCompleted: {
        loaded = true
        popup = popupComponent.createObject(null, { app: root })
        run("current", "current")
        run("size", "size")
    }
    onOpenChanged: {
        Backend.noteGalleryOpen(open, filesModel.count)
        if (open) {
            run("current", "current")
            run("size", "size")          // a 4K monitor may have been plugged in since
            run("thumbs --sizes", "thumbs")
            // nothing in the library yet: the first thing to see is something to pick
            if (filesModel.status === FolderListModel.Ready && filesModel.count === 0) tab = 1
        } else {
            toastText = ""
        }
    }

    // A folder model whose folder is missing as it loads shows the one the app was started in instead: from the Start
    // menu that is System32, whose icons filled the library on every new PC. So it starts on a folder that is always
    // there and holds no pictures, and the backend names the library only while there is one.
    FolderListModel {
        id: filesModel
        folder: root.loaded ? Backend.libraryModel : Backend.ownFolder
        nameFilters: Backend.nameFilters
        showDirs: false
        caseSensitive: false
        sortField: FolderListModel.Time     // newest first: what you just added is at the top
    }
    // thumbnails that exist so far: a tile shows its thumbnail once `wall thumbs` has made it, the picture
    // itself (decoded at thumbnail size) until then
    FolderListModel {
        id: thumbFiles
        folder: root.loaded ? Backend.thumbsModel : Backend.ownFolder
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

    // The gallery and Settings are top-level windows made with no parent. Declared inside this Item, Qt (6.7
    // and later) would make them child windows of it, and since this Item is never on screen, they could
    // never show.
    Component { id: popupComponent; Popup {} }
    Component { id: settingsComponent; Settings {} }
    property var popup: null
    property var settingsWindow: null

    Connections {
        target: Backend
        function onSettingsRequested() {
            if (!root.settingsWindow) {
                root.settingsWindow = settingsComponent.createObject(null)
                if (Backend.offscreen) {          // tools/render.py
                    root.settingsWindow.flags = root.settingsWindow.flags | Qt.WindowDoesNotAcceptFocus
                    root.settingsWindow.x = -20000; root.settingsWindow.y = -20000
                }
            }
            root.settingsWindow.show()
            root.settingsWindow.raise()
            if (!Backend.offscreen) root.settingsWindow.requestActivate()
        }
    }
}
