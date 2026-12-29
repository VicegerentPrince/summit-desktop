import QtQuick
import QtQuick.Window
import org.kde.kirigami as Kirigami

// Where pictures are still to come: a wall of glass with a pane for each, and one light passing over all of them.
// It stands still behind the grid as one single quad, and its shader finds the panes from the grid's own numbers. So
// no pane is ever made or thrown away while the gallery scrolls, every picture simply comes up over its own, and once
// the last one is there the wall is gone and nothing runs.
ShaderEffect {
    id: wall

    required property Item source          // the Scene behind it
    property bool shown: false
    property point origin                  // where the first pane begins: negative once scrolled
    property size cell                     // from one pane to the next
    property size pane                     // one pane
    property real radius: 14
    property real columns: 4
    property real count: 0
    property real bevel: 11
    property real bend: 15
    property real veil: 0.07
    property real frost: 2                 // mip level at scale 1, as in Glass.qml

    property real light: 0
    property real appear: 1
    readonly property bool still: Kirigami.Units.longDuration <= 1       // animations are switched off
    property real glow: still ? 0 : 1

    property variant scene: source
    property size size: Qt.size(width, height)
    property real px: 1 / (Window.window ? Window.window.devicePixelRatio : 1)
    property real frostLod: frost + Math.log2(Math.max(1, 1 / px))
    property vector2d frostSpread: source && source.width > 0 ? Qt.vector2d(Math.pow(2, frost) / source.width, Math.pow(2, frost) / source.height)
                                                              : Qt.vector2d(0, 0)
    property vector2d uvOffset: Qt.vector2d(0, 0)
    property vector2d uvScale: Qt.vector2d(1, 1)

    visible: shown && source !== null
    // closed while pictures are still on their way, the window draws nothing, and nothing runs
    readonly property bool live: visible && !still && Window.visibility !== Window.Hidden

    // its place in the scene, looked up again with every frame while it shows: the tab slides, the window pours open
    function place() {
        if (!visible || source.width <= 0 || source.height <= 0) return
        const p = wall.mapToItem(source, 0, 0)
        uvOffset = Qt.vector2d(p.x / source.width, p.y / source.height)
        uvScale = Qt.vector2d(width / source.width, height / source.height)
    }
    onVisibleChanged: place()
    onWidthChanged: place()
    onHeightChanged: place()
    FrameAnimation { running: wall.live && (passing.running || up.running); onTriggered: wall.place() }

    // A dozen times without a break mean that the connection is dead, and that must not keep the computer drawing: the
    // wall stays, but the light rests until something happens again.
    NumberAnimation on light {
        id: passing
        running: wall.live
        from: 0; to: 1
        duration: 1600
        loops: 12
    }
    function wake() { if (live && !passing.running) passing.start() }
    // the panes come up one after the other, for when nothing was there before
    function comeUp() { if (!still) up.restart() }
    NumberAnimation { id: up; target: wall; property: "appear"; from: 0; to: 1; duration: 520 * Kirigami.Units.longDuration / 200; easing.type: Easing.OutCubic }

    fragmentShader: Qt.resolvedUrl("shaders/panes.frag.qsb")
}
