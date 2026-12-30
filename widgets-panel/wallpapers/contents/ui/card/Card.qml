/*
    The desktop card: Summit Wallpapers as a glass card like the ones beside it, with the pictures in a
    row centred on the one in use. The ones beside it are what `wall prev` and `wall next` give, the
    same as scrolling on the panel icon.

      scroll .............. step through the pictures; the wallpaper follows once you stop
      click a side one .... use it
      click the middle .... the gallery (Library and Discover), grown out of the card
      middle-click ........ a random one, as on the panel icon

    It shows what the desktop really shows: the wallpaper's own setting is watched, so a change from
    the panel icon, a terminal or System Settings moves the row at once, with no polling.

    Performance rule: nothing moves unless you move it, and a still card redraws nothing.
*/
import QtQuick
import QtQuick.Layouts
import QtQuick.Window
import Qt.labs.folderlistmodel
import org.kde.plasma.plasmoid
import org.kde.kirigami as Kirigami
import "../components"
import "../parts"
import "../gallery" as Gallery

Item {
    id: card
    required property var app

    Layout.preferredWidth: card.width > 0 ? card.width : 368
    Layout.preferredHeight: card.height > 0 ? card.height : 176
    Layout.minimumWidth: 176
    Layout.minimumHeight: 144

    // Designed at 368 x 176, the size of the Music and Timer cards. A bigger card scales up from that
    // like the cards beside it; a narrower one keeps the type size and shows one picture at a time.
    readonly property real u: Math.min(height / 176, Math.max(1, width / 368))
    readonly property real pad: Math.round(20 * u)
    readonly property real small: Math.max(10, Math.round(12 * u))

    // Inter Display ships inside the widget (contents/fonts), so the card looks the same everywhere
    FontLoader { id: interMedium; source: Qt.resolvedUrl("../../fonts/InterDisplay-Medium.ttf") }
    readonly property string face: interMedium.status === FontLoader.Ready ? interMedium.font.family : "Inter Display"

    MacOSColors {
        id: colors
        styleMode: Plasmoid.configuration.styleMode
        appearance: Plasmoid.configuration.appearance
    }
    readonly property color ink: colors.foreground
    function inkAt(a) { return Qt.rgba(ink.r, ink.g, ink.b, a) }

    // ---- the pictures, in the order `wall next` walks them (by name, as Python sorts paths)
    FolderListModel {
        id: names
        folder: card.app.library
        nameFilters: ["*.jpg", "*.jpeg", "*.png", "*.webp", "*.avif"]
        caseSensitive: false            // wall takes .JPG too
        showDirs: false
        sortField: FolderListModel.Name
        sortCaseSensitive: true
    }
    readonly property int count: names.count
    readonly property bool ready: names.status === FolderListModel.Ready
    readonly property bool empty: ready && count === 0
    function pathAt(i) { return i >= 0 && i < count ? String(names.get(i, "filePath")) : "" }
    function indexOfPath(p) { return p === "" ? -1 : names.indexOf(card.app.fileUrl(p)) }

    // ---- what the desktop shows
    // The image setting of this desktop's wallpaper changes with every switch, whoever makes it. A
    // frosted copy (a second screen with `wall frost on`) stands for the picture in use: `wall current`.
    readonly property var wallpaperItem: Plasmoid.containment ? Plasmoid.containment.wallpaperGraphicsObject : null
    readonly property string onScreen: {
        const c = wallpaperItem && wallpaperItem.configuration ? wallpaperItem.configuration.Image : undefined
        if (!c) return ""
        const s = String(c).replace(/^file:\/\//, "")
        try { return decodeURIComponent(s) } catch (e) { return s }
    }
    readonly property bool frosted: /\/summit\/frosted\/frost-[0-9a-f]+\.jpg$/.test(onScreen)
    // the picture in use: what this desktop shows, or what wall last set when this desktop shows a copy
    readonly property string inUse: onScreen !== "" && !frosted ? onScreen : card.app.current
    readonly property int inUseIndex: { count; ready; return indexOfPath(inUse) }
    // Keep `current` (the gallery's mark) in step with switches made elsewhere: the panel icon, a
    // terminal, System Settings. Not while a switch of this widget's own is under way: the desktop
    // passes through it on the way to the new picture. What is not from the library may be a copy, or one of Plasma's own,
    // which are folders: `wall` knows the picture.
    onOnScreenChanged: {
        if (onScreen === "") return
        if (!onScreen.startsWith(card.app.libraryPath + "/")) card.app.run("current", "current")
        else if (card.app.current !== onScreen && !card.app.switching()) card.app.current = onScreen
    }

    // ---- where the row is
    property int pending: -1        // stepped to, not used yet: the row shows it while the wallpaper catches up
    readonly property int shown: pending >= 0 && pending < count ? pending : Math.max(0, inUseIndex)
    onShownChanged: Qt.callLater(card.place)
    onCountChanged: { if (pending >= count) pending = -1; Qt.callLater(card.place) }

    function step(d) {
        if (count < 2) return
        pending = ((shown + d) % count + count) % count
        settle.restart()
    }
    function pick(i) {
        if (i < 0 || i >= count) return
        pending = i
        settle.stop()
        use()
    }
    function use() {
        const path = pathAt(pending)
        if (path === "" || path === inUse) { pending = -1; return }     // nothing to change
        // `current` can be behind this desktop (it changed while a switch of ours was running): set it anyway
        if (path === card.app.current) card.app.run("set " + card.app.quote(path), "set")
        else card.app.use(path)
        catchUp.restart()
    }
    // the desktop shows the picture stepped to: the row has nothing more to wait for
    onInUseChanged: if (pending >= 0 && !settle.running && pathAt(pending) === inUse) { pending = -1; catchUp.stop() }
    Timer { id: settle; interval: 450; onTriggered: card.use() }
    // a switch that never shows (wall failed): the row goes back to what the desktop shows
    Timer { id: catchUp; interval: 5000; onTriggered: if (!settle.running) card.pending = -1 }

    // near: slide there; far (a random pick, a choice in the gallery): be there
    function place() {
        if (count === 0 || shown >= count) return
        const d = Math.abs(shown - view.currentIndex)
        view.highlightMoveDuration = Math.min(d, count - d) <= 2 ? 420 * Kirigami.Units.longDuration / 200 : 0
        view.currentIndex = shown
    }

    property bool wasOpen: false     // a click outside closes the gallery first: that click must not reopen it
    function openGallery(tab) {
        if (tab !== undefined) card.app.tab = tab
        card.app.open = !wasOpen
    }

    Component.onCompleted: card.app.run("thumbs", "thumbs")

    HoverHandler { id: hover }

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

    // scrolling anywhere on the card steps; the middle button picks one at random
    MouseArea {
        anchors.fill: parent
        acceptedButtons: Qt.MiddleButton
        property real acc: 0
        onClicked: card.app.run("random", "random")
        onWheel: wheel => {
            acc += wheel.angleDelta.y !== 0 ? wheel.angleDelta.y : wheel.angleDelta.x
            if (Math.abs(acc) < 120 || gate.running) return
            card.step(acc > 0 ? -1 : 1)
            acc = 0
            gate.start()
        }
        Timer { id: gate; interval: 140 }
    }

    // ---- header: what this is; where you are, or on hover what you can do
    Item {
        id: header
        x: card.pad
        y: Math.round(18 * card.u)
        width: card.width - 2 * card.pad
        height: Math.round(22 * card.u)

        Row {
            id: title
            anchors.verticalCenter: parent.verticalCenter
            spacing: Math.round(7 * card.u)
            Glyph {
                anchors.verticalCenter: parent.verticalCenter
                width: Math.round(15 * card.u); height: width
                name: "image"
                color: Kirigami.Theme.highlightColor
            }
            Text {
                id: titleText
                anchors.verticalCenter: parent.verticalCenter
                // a narrow card shows the name alone (no count, no buttons): its one picture opens the gallery
                visible: !card.peek || header.width - (x + implicitWidth) >= Math.max(where.implicitWidth, actions.width) + Math.round(10 * card.u)
                text: "Wallpapers"
                color: card.ink
                opacity: 0.9
                font.family: card.face
                font.pixelSize: Math.round(13 * card.u)
                font.weight: Font.DemiBold
            }
        }

        Row {
            id: where
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            spacing: 0
            opacity: hover.hovered || card.empty || card.count === 0 || !card.peek ? 0 : 1
            visible: opacity > 0
            Behavior on opacity { NumberAnimation { duration: Kirigami.Units.longDuration * 0.8 } }
            transform: Translate {
                x: hover.hovered ? -8 * card.u : 0
                Behavior on x { NumberAnimation { duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }
            }
            readonly property bool placed: card.pending >= 0 || card.inUseIndex >= 0
            Text {
                visible: where.placed
                text: (card.shown + 1).toLocaleString(Qt.locale(), "f", 0)
                color: card.ink
                opacity: 0.85
                font.family: card.face
                font.pixelSize: card.small
                font.weight: Font.DemiBold
                font.features: { "tnum": 1 }
            }
            Text {
                text: where.placed ? " of " + card.count.toLocaleString(Qt.locale(), "f", 0)
                                   : card.count.toLocaleString(Qt.locale(), "f", 0) + (card.count === 1 ? " picture" : " pictures")
                color: card.ink
                opacity: 0.45
                font.family: card.face
                font.pixelSize: card.small
                font.weight: Font.Medium
                font.features: { "tnum": 1 }
            }
        }

        Row {
            id: actions
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            spacing: Math.round(6 * card.u)
            opacity: hover.hovered && !card.empty && card.peek ? 1 : 0
            visible: opacity > 0
            Behavior on opacity { NumberAnimation { duration: Kirigami.Units.longDuration * 0.8 } }
            transform: Translate {
                x: hover.hovered ? 0 : 8 * card.u
                Behavior on x { NumberAnimation { duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }
            }
            CardButton {
                size: Math.round(24 * card.u)
                tone: card.ink
                icon: "media-playlist-shuffle-symbolic"
                tip: "Shuffle"
                onClicked: card.app.run("random", "random")
            }
            CardButton {
                size: Math.round(24 * card.u)
                tone: card.ink
                icon: "view-grid-symbolic"
                tip: "Open the gallery"
                onPressed: card.wasOpen = card.app.open
                onClicked: card.openGallery()
            }
        }
    }

    // ---- the row of pictures
    // The room for the pictures: below the header, inside the card's padding.
    Item {
        id: room
        x: card.pad
        y: header.y + header.height + Math.round(12 * card.u)
        width: card.width - 2 * card.pad
        height: card.height - y - Math.round(18 * card.u)
    }
    // A card with room to spare shows the neighbours peeking in at the sides; a narrow one, one picture.
    readonly property bool peek: room.width >= 240
    // The middle picture takes 60 % of the row on a card of the usual shape, up to 74 % on a squarer one.
    readonly property real tileW: {
        if (!peek) return room.width
        const share = 0.6 + 0.14 * Math.max(0, Math.min(1, (room.height / room.width - 0.33) / 0.27))
        return Math.min(room.width * share, room.height * 16 / 9)
    }
    // As tall as the room allows: up to 4:3 on a card of the usual shape, up to square on a tall one.
    // Thumbnails are 16:9; a little crop at the sides costs nothing.
    readonly property real tileH: Math.min(room.height,
        tileW * (0.75 + 0.25 * Math.max(0, Math.min(1, (room.height / room.width - 0.6) / 0.3))))
    readonly property real gap: Math.round(10 * card.u)
    readonly property real pitch: tileW + gap
    readonly property real tileRadius: Math.round(14 * card.u)
    // the pictures beside the middle one recede under a veil of the card's colour
    readonly property real shade: colors.isSolid ? 0.5 : 0.3
    readonly property color shadeColor: colors.isSolid ? colors.solidBackground : colors.glassTint
    // Each picture is decoded at the size it is drawn on this screen, a little more for the lift under
    // the pointer. The thumbnails (640 x 360) cover the usual card; a tall card on a HiDPI screen needs
    // more than they hold, so it takes the picture itself (a JPEG decodes straight to a smaller size).
    readonly property size decodeSize: Qt.size(Math.ceil(tileW * 1.03 * Screen.devicePixelRatio / 16) * 16,
                                               Math.ceil(tileH * 1.03 * Screen.devicePixelRatio / 16) * 16)
    readonly property bool thumbsHold: decodeSize.width <= 640 && decodeSize.height <= 360
    // pictures on the path: every one that can show, and one more each side to slide in
    readonly property int slots: {
        const side = Math.max(1, Math.ceil((room.width / 2 - tileW / 2) / pitch)) + 1
        return Math.max(0, Math.min(count, 2 * side + 1))
    }

    // the strip, with room above and below for the pictures' shadows; it fades out at its ends
    Item {
        id: stage
        readonly property real shadowRoom: Math.round(14 * card.u)
        x: room.x
        y: room.y - shadowRoom
        width: room.width
        height: room.height + 2 * shadowRoom
        visible: card.count > 0
        clip: !card.peek

        // the neighbours fade into the glass at the ends instead of being cut off (the gallery's own fade)
        readonly property real edge: Math.min(0.2, Math.round(30 * card.u) / Math.max(1, width))
        layer.enabled: card.peek
        layer.effect: ShaderEffect {
            fragmentShader: Qt.resolvedUrl("../gallery/shaders/edgefade.frag.qsb")
            property vector4d fade: Qt.vector4d(stage.edge, 0, stage.edge, 0)
        }

        PathView {
            id: view
            anchors.fill: parent
            model: names
            interactive: false
            pathItemCount: card.slots
            preferredHighlightBegin: 0.5
            preferredHighlightEnd: 0.5
            highlightRangeMode: PathView.StrictlyEnforceRange
            snapMode: PathView.SnapToItem
            movementDirection: PathView.Shortest
            path: card.slots >= 3 ? wide : few

            delegate: CardTile {
                id: tile
                required property int index
                required property url fileUrl
                required property string fileBaseName
                readonly property bool middle: PathView.isCurrentItem
                // a side picture brightens under the pointer, so it reads as something to click
                property real lit: hovered && !middle ? 1 : 0
                Behavior on lit { NumberAnimation { duration: 120 * Kirigami.Units.longDuration / 200 } }
                width: card.tileW
                height: card.tileH
                z: PathView.itemZ !== undefined ? PathView.itemZ : 0
                shade: (PathView.itemShade !== undefined ? PathView.itemShade : 0) * (1 - 0.8 * lit)
                shadeColor: card.shadeColor
                radius: card.tileRadius
                tone: card.inkAt(0.08)
                decodeSize: card.decodeSize
                // its thumbnail may be made while it shows; the picture that is there by then stays, or it would blink
                readonly property string small: card.thumbsHold && card.app.thumbSet[fileBaseName] ? card.app.thumbs + encodeURIComponent(fileBaseName) + ".jpg" : ""
                property bool stays: false
                onReadyChanged: if (ready && small === "") stays = true
                picture: small !== "" && !stays ? small : fileUrl
                fallback: fileUrl
                onPressed: card.wasOpen = card.app.open
                onClicked: middle ? card.openGallery() : card.pick(index)
            }
        }
        // three and more: the neighbours veiled; past them the strip's own fade takes them away
        Path {
            id: wide
            readonly property real c: view.width / 2
            readonly property real m: view.height / 2
            readonly property real end: card.slots / 2 * card.pitch
            startX: c - end; startY: m
            PathAttribute { name: "itemShade"; value: card.shade }
            PathAttribute { name: "itemZ"; value: 0 }
            PathLine { x: wide.c - card.pitch; y: wide.m }
            PathAttribute { name: "itemShade"; value: card.shade }
            PathAttribute { name: "itemZ"; value: 1 }
            PathLine { x: wide.c; y: wide.m }
            PathAttribute { name: "itemShade"; value: 0 }
            PathAttribute { name: "itemZ"; value: 2 }
            PathLine { x: wide.c + card.pitch; y: wide.m }
            PathAttribute { name: "itemShade"; value: card.shade }
            PathAttribute { name: "itemZ"; value: 1 }
            PathLine { x: wide.c + wide.end; y: wide.m }
            PathAttribute { name: "itemShade"; value: card.shade }
            PathAttribute { name: "itemZ"; value: 0 }
        }
        // one or two pictures
        Path {
            id: few
            readonly property real c: view.width / 2
            readonly property real m: view.height / 2
            readonly property real end: Math.max(1, card.slots) / 2 * card.pitch
            startX: c - end; startY: m
            PathAttribute { name: "itemShade"; value: card.shade }
            PathAttribute { name: "itemZ"; value: 1 }
            PathLine { x: few.c; y: few.m }
            PathAttribute { name: "itemShade"; value: 0 }
            PathAttribute { name: "itemZ"; value: 2 }
            PathLine { x: few.c + few.end; y: few.m }
            PathAttribute { name: "itemShade"; value: card.shade }
            PathAttribute { name: "itemZ"; value: 1 }
        }
    }
    // the gallery grows out of the middle picture
    Item {
        id: dropPoint
        width: 46; height: 46
        x: room.x + (room.width - width) / 2
        y: room.y + (room.height - height) / 2
    }
    Gallery.Popup { app: card.app; anchorItem: dropPoint }

    // on hover, one step either way, over the ends of the row
    CardButton {
        x: room.x + Math.round(4 * card.u)
        y: room.y + (room.height - height) / 2
        size: Math.round(28 * card.u)
        overPicture: true
        icon: "go-previous-symbolic"
        tip: "Previous"
        opacity: hover.hovered && card.count > 1 ? 1 : 0
        visible: opacity > 0
        Behavior on opacity { NumberAnimation { duration: Kirigami.Units.longDuration * 0.8 } }
        onClicked: card.step(-1)
    }
    CardButton {
        x: room.x + room.width - width - Math.round(4 * card.u)
        y: room.y + (room.height - height) / 2
        size: Math.round(28 * card.u)
        overPicture: true
        icon: "go-next-symbolic"
        tip: "Next"
        opacity: hover.hovered && card.count > 1 ? 1 : 0
        visible: opacity > 0
        Behavior on opacity { NumberAnimation { duration: Kirigami.Units.longDuration * 0.8 } }
        onClicked: card.step(1)
    }

    // ---- nothing in the library yet
    Column {
        anchors.centerIn: room
        width: room.width
        spacing: Math.round(6 * card.u)
        visible: card.empty
        Text {
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            text: "No wallpapers yet"
            color: card.ink
            opacity: 0.9
            font.family: card.face
            font.pixelSize: Math.round(14 * card.u)
            font.weight: Font.DemiBold
        }
        Text {
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.WordWrap
            maximumLineCount: 2
            elide: Text.ElideRight
            // the folder on a line of its own, never broken at a slash; where the first line would not
            // fit, only the way to Discover
            text: hintLine.width <= width ? hintLine.text + "\n~/Pictures/Wallpapers" : "Find some in Discover"
            color: card.ink
            opacity: 0.55
            font: hintLine.font
            TextMetrics {
                id: hintLine
                text: "Find some in Discover, or drop your own into"
                font.family: card.face
                font.pixelSize: card.small
                font.weight: Font.Medium
            }
        }
        Item { width: 1; height: Math.round(2 * card.u) }
        Rectangle {
            anchors.horizontalCenter: parent.horizontalCenter
            width: discoverRow.implicitWidth + Math.round(24 * card.u)
            height: Math.round(28 * card.u)
            radius: height / 2
            color: card.inkAt(discoverHit.pressed ? 0.3 : (discoverHit.containsMouse ? 0.22 : 0.14))
            Behavior on color { ColorAnimation { duration: 120 } }
            Row {
                id: discoverRow
                anchors.centerIn: parent
                spacing: Math.round(6 * card.u)
                Kirigami.Icon {
                    anchors.verticalCenter: parent.verticalCenter
                    width: Math.round(14 * card.u); height: width
                    source: "globe-symbolic"
                    isMask: true
                    color: card.ink
                }
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: "Discover"
                    color: card.ink
                    font.family: card.face
                    font.pixelSize: card.small
                    font.weight: Font.DemiBold
                }
            }
            MouseArea {
                id: discoverHit
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onPressed: card.wasOpen = card.app.open
                onClicked: card.openGallery(1)
            }
        }
    }
}
