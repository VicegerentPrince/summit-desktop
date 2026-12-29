import QtQuick
import QtQuick.Window
import QtQuick.Effects
import Summit.Native
import Summit.Kit as Kirigami
import "gallery"

// The gallery's window, the Windows port of the Plasma widget's gallery/Popup.qml: frameless and fully
// transparent, with one slab of glass in it. The slab grows out of the tray icon and goes back into it, on two
// springs, so width and height arrive one after the other and the drop visibly pours into shape. Any open or
// close can be reversed halfway.
//
// On Plasma the dialog finds its own place beside the panel; here Backend.popupGeometry() works it out from the
// tray icon and the taskbar, on whichever screen and edge they are.
Window {
    id: dlg
    required property var app
    objectName: "gallery"

    flags: Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.NoDropShadowWindowHint
    color: "transparent"
    visible: false
    title: "Summit Wallpapers"

    // everything in this window's coordinates; replaced by Backend.popupGeometry() each time it opens
    property var geo: ({ x: 0, y: 0, width: 1052, height: 752, slabX: 44, slabY: 44, slabW: 964, slabH: 664,
                         iconX: 526, iconY: 752, screenX: 0, screenY: 0, screenW: 1920, screenH: 1080 })

    onActiveChanged: if (!active && app.open && !Backend.isDoubleClick()) { Backend.noteFocusLost(); app.open = false }

    function place() {
        geo = Backend.popupGeometry()
        dlg.x = geo.x
        dlg.y = geo.y
        dlg.width = geo.width
        dlg.height = geo.height
    }

    FocusScope {
        id: win
        // sized from the window itself: the content item of a window that is not on screen yet can be 0 x 0
        width: dlg.width
        height: dlg.height
        focus: true

        readonly property real slabW: dlg.geo.slabW
        readonly property real slabH: dlg.geo.slabH

        function clamp(v, lo, hi) { return Math.max(lo, Math.min(hi, v)) }
        function mix(a, b, t) { return a + (b - a) * t }

        readonly property real toL: dlg.geo.slabX
        readonly property real toT: dlg.geo.slabY
        readonly property real toR: toL + slabW
        readonly property real toB: toT + slabH

        // the drop it starts from, over the tray icon (the icon itself is outside this window, on the taskbar)
        readonly property real dropSize: 46
        readonly property real fromX: clamp(dlg.geo.iconX, dropSize / 2, width - dropSize / 2)
        readonly property real fromY: clamp(dlg.geo.iconY, dropSize / 2, height - dropSize / 2)

        Spring { id: growW; response: dlg.app.open ? 0.42 : 0.26; damping: dlg.app.open ? 0.86 : 1 }
        Spring { id: growH; response: dlg.app.open ? 0.5 : 0.22; damping: dlg.app.open ? 0.9 : 1
                 onValueChanged: if (value < 0.015 && target === 0) dlg.visible = false }

        readonly property bool morphing: growW.moving || growH.moving
        readonly property real settled: Math.min(growW.value, growH.value)

        readonly property real nowL: mix(fromX - dropSize / 2, toL, growW.value)
        readonly property real nowR: mix(fromX + dropSize / 2, toR, growW.value)
        readonly property real nowT: mix(fromY - dropSize / 2, toT, growH.value)
        readonly property real nowB: mix(fromY + dropSize / 2, toB, growH.value)

        Connections {
            target: dlg.app
            function onOpenChanged() {
                if (dlg.app.open) {
                    if (!dlg.visible) {
                        dlg.place()
                        growW.jump(0); growH.jump(0)
                        idle.stop(); content.active = true
                        dlg.visible = true
                        Backend.prepareWindow(dlg)
                    }
                    Backend.activate(dlg)
                    win.forceActiveFocus()
                    growW.target = 1; growH.target = 1
                    if (content.item) content.item.opened()
                } else {
                    growW.target = 0; growH.target = 0
                    idle.restart()
                }
            }
        }
        // let go of the pictures a while after closing; opening again soon stays instant
        Timer { id: idle; interval: 120000; onTriggered: if (!dlg.app.open) content.active = false }

        Keys.onEscapePressed: dlg.app.open = false

        // a press beside the slab closes the gallery, as a press anywhere else on the desktop does
        MouseArea {
            width: win.width
            height: win.height
            onPressed: mouse => {
                if (mouse.x >= win.nowL && mouse.x <= win.nowR && mouse.y >= win.nowT && mouse.y <= win.nowB)
                    mouse.accepted = false
                else
                    dlg.app.open = false
            }
        }

        // ---- the desktop, exactly where it is behind this window
        Item {
            id: desk
            x: dlg.geo.screenX
            y: dlg.geo.screenY
            width: dlg.geo.screenW
            height: dlg.geo.screenH

            Image {
                id: back
                anchors.fill: parent
                fillMode: Image.PreserveAspectCrop
                asynchronous: true
                sourceSize.width: Math.round(desk.width * dlg.devicePixelRatio)
                sourceSize.height: Math.round(desk.height * dlg.devicePixelRatio)
                cache: false
            }
            Image {
                id: front
                anchors.fill: parent
                fillMode: Image.PreserveAspectCrop
                asynchronous: true
                sourceSize: back.sourceSize
                cache: false
                opacity: 0
                onStatusChanged: if (status === Image.Ready) fade.restart()
            }
            NumberAnimation {
                id: fade
                target: front
                property: "opacity"
                from: 0; to: 1
                duration: Kirigami.Units.veryLongDuration * 2
                easing.type: Easing.InOutSine
                onFinished: { back.source = front.source; }
            }
            Connections {
                target: back
                function onStatusChanged() { if (back.status === Image.Ready && front.opacity === 1) { front.opacity = 0; front.source = "" } }
            }
            readonly property string want: dlg.app.current
            onWantChanged: {
                if (want === "") return
                if (back.source == "") back.source = dlg.app.fileUrl(want)
                else front.source = dlg.app.fileUrl(want)
            }
        }
        Scene {
            id: deskScene
            width: win.width
            height: win.height
            sourceItem: desk
            sourceRect: Qt.rect(-desk.x, -desk.y, win.width, win.height)
            // glass on this scene follows its own moves; a look says when it moves the glass itself
            tracking: content.item !== null && content.item.movesGlass === true
        }

        // ---- the slab
        RectangularShadow {
            x: win.nowL; y: win.nowT
            width: win.nowR - win.nowL; height: win.nowB - win.nowT
            radius: Math.min(30, height / 2)
            blur: 42
            offset: Qt.vector2d(0, 12)
            spread: -6
            color: Qt.rgba(0, 0, 0, 0.46 * Math.min(1, win.settled * 1.4))
        }
        Glass {
            id: slab
            x: win.nowL; y: win.nowT
            width: win.nowR - win.nowL; height: win.nowB - win.nowT
            source: content.item && content.item.slabSource ? content.item.slabSource : deskScene
            radius: 100 * win.settled + height / 2 * (1 - win.settled)
            roundness: 2 + 5.5 * win.settled
            refractThickness: 34
            refractScale: 62
            specStrength: 0.7
            depth: 0.85
            gloss: 0.9
            fresnel: 0.45
            tintAlpha: content.item ? content.item.slabTint : 0.2
            frost: content.item ? content.item.slabFrost : 2
            frostPx: 3
            magnify: content.item ? content.item.slabMagnify : 0.5
            vibrancy: content.item ? content.item.slabVibrancy : 1.4
            legibility: content.item ? content.item.slabLegibility : 0.65
            shade: content.item ? content.item.slabShade : 0.5
            mousePos: hover.hovered ? Qt.vector2d((hover.point.position.x - x) / width, (hover.point.position.y - y) / height)
                                    : Qt.vector2d(-1, -1)
            mouseFade: hover.hovered ? 1 : 0
            Behavior on mouseFade { NumberAnimation { duration: 180 * Kirigami.Units.longDuration / 200 } }
        }
        HoverHandler { id: hover }

        // ---- with several screens: where a click puts the picture, on glass just above the slab
        Segmented {
            id: screenBar
            visible: Backend.screenCount > 1 && win.toT >= height + 8
            x: win.toL + (win.slabW - width) / 2
            y: win.toT - height - 8
            opacity: Math.max(0, Math.min(1, (win.settled - 0.6) / 0.4))
            scene: deskScene
            itemHeight: 30
            model: {
                const items = [{ text: "All screens", icon: "" }]
                for (let i = 1; i <= Backend.screenCount; i++) items.push({ text: i === 1 ? "Main screen" : "Screen " + i, icon: "" })
                return items
            }
            currentIndex: Backend.targetScreen + 1
            onPicked: index => Backend.setTargetScreen(index - 1)
        }

        // ---- what is on it
        Item {
            id: clipper
            x: win.nowL; y: win.nowT
            width: win.nowR - win.nowL; height: win.nowB - win.nowT
            clip: win.morphing
            Loader {
                id: content
                x: win.toL - clipper.x
                y: win.toT - clipper.y
                width: win.slabW
                height: win.slabH
                focus: true
                active: false
                asynchronous: false
                opacity: Math.max(0, Math.min(1, (win.settled - 0.55) / 0.4))
                readonly property string view: ["Clear", "Float", "Stage"][dlg.app.galleryStyle] || "Float"
                onViewChanged: if (active) load()
                onActiveChanged: if (active && !item) load()
                function load() {
                    setSource("views/" + view + ".qml", { app: dlg.app, desk: deskScene })
                }
                onLoaded: {
                    item.morphing = Qt.binding(() => win.morphing)
                    item.opened()
                }
            }
            Toast {
                app: dlg.app
                scene: content.item && content.item.toastScene ? content.item.toastScene : deskScene
                bottomGap: content.item ? content.item.toastGap : 16
                x: 0
            }
            PinOffer {
                app: dlg.app
                scene: content.item && content.item.toastScene ? content.item.toastScene : deskScene
                bottomGap: content.item ? content.item.toastGap : 16
            }
        }
    }
}
