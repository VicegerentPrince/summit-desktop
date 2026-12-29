import QtQuick
import org.kde.kirigami as Kirigami

// The topics. Folded they are one line: turn the wheel, swipe, drag it, or use the arrows at its ends. The one you
// pick moves to the middle, so its neighbours are always a click away. The button at the end unfolds the line into
// all of them at once; picking one folds it again. Every chip keeps its size and glides between its two places.
Item {
    id: topics
    property var model: []                 // [[label, key], ...]
    property string currentKey: ""
    property Item scene: null              // what the arrows' glass lies over
    property bool upwards: false           // the other lines go above this one, not below it
    property bool unfolded: false
    readonly property real spread: opening.value       // 0 one line, 1 all of them
    readonly property bool moving: opening.moving
    signal picked(var chip)

    readonly property real line: 34
    readonly property real pitch: 37
    implicitHeight: line + spread * (plan.lines - 1) * pitch
    // where the one line is, and stays
    readonly property real base: upwards ? height - line : 0

    function mix(a, b, t) { return a + (b - a) * t }
    // folded at once, for when nobody sees it
    function fold() { unfolded = false; opening.rest() }
    onCurrentKeyChanged: unfolded = false
    Spring { id: opening; target: topics.unfolded ? 1 : 0; response: topics.unfolded ? 0.44 : 0.32; damping: topics.unfolded ? 0.88 : 1 }

    // ---- where every chip goes: `at` on the one line; x, y and w once unfolded
    readonly property var plan: {
        const widths = []
        for (let i = 0; i < chips.count; i++) { const c = chips.itemAt(i); if (!c) return { lines: 1, chips: [] }; widths.push(c.natural) }
        // The button takes the end of the line that stays. As few lines as will hold them all, each about as full as
        // the others: the narrowest width that still gives that number.
        const room = (k, last) => width - ((upwards ? k === last : k === 0) ? all.width + 8 : 0)
        const wrap = (limit, count) => {
            const lines = [[]]
            let used = 0
            widths.forEach((w, i) => {
                const k = lines.length - 1
                if (lines[k].length > 0 && used + w > Math.min(limit, room(k, count - 1))) { lines.push([]); used = 0 }
                lines[lines.length - 1].push(i)
                used += w + 6
            })
            return lines
        }
        let count = 1
        while (count < widths.length && wrap(width, count).length > count) count++
        let low = 0, high = width
        while (high - low > 2) { const half = (low + high) / 2; if (wrap(half, count).length > count) low = half; else high = half }
        const lines = wrap(high, count), places = []
        let at = 0
        lines.forEach((chips, k) => {
            const own = chips.reduce((sum, i) => sum + widths[i], 0)
            const more = Math.max(0, (room(k, count - 1) - own - 6 * (chips.length - 1)) / chips.length)      // flush at both ends
            let x = 0
            for (const i of chips) {
                places[i] = { at: at, own: widths[i], x: x, w: widths[i] + more, y: (upwards ? k - lines.length + 1 : k) * pitch }
                at += widths[i]; x += widths[i] + more + 6
            }
        })
        return { lines: lines.length, chips: places, length: at }
    }

    // ---- the one line, sideways
    readonly property real shownWidth: Math.max(0, width - all.width - 8)
    readonly property real furthest: Math.max(0, (plan.length || 0) - shownWidth)
    onFurthestChanged: if (slide.target > furthest) slide.jump(furthest)
    Spring { id: slide; response: 0.4; Component.onCompleted: jump(0) }
    function slideTo(x) { slide.target = Math.max(0, Math.min(furthest, x)) }
    function slideBy(pixels) { slide.jump(Math.max(0, Math.min(furthest, slide.value + pixels))) }     // under the fingers
    function leave(speed) {                    // let go of: it runs on a little
        speed = Math.max(-2400, Math.min(2400, speed))
        slide.velocity = speed
        slideTo(slide.value + speed * 0.16)
    }
    function page(way) {                       // the arrows: almost all that shows is new, and starts with a whole chip
        const to = slide.target + way * (shownWidth - 90), next = plan.chips.find(c => c.at >= to)
        slideTo(way > 0 || !next ? to : next.at - 34)
    }

    readonly property int currentIndex: model.findIndex(t => t[1] === currentKey)
    readonly property var current: currentIndex >= 0 && currentIndex < plan.chips.length ? plan.chips[currentIndex] : null
    readonly property real currentAt: current ? current.at : -1
    onCurrentAtChanged: {
        if (!current) return
        const to = Math.max(0, Math.min(furthest, current.at + current.own / 2 - shownWidth / 2))
        if (spread < 0.5) { slide.target = to; return }
        slide.jump(to); leftEdge.rest(); rightEdge.rest()      // picked among all of them: it goes straight to its new place
    }
    Spring { id: leftEdge;  target: topics.current ? topics.current.at : 0; response: target > value ? 0.44 : 0.28 }
    Spring { id: rightEdge; target: topics.current ? topics.current.at + topics.current.own : 0; response: target > value ? 0.28 : 0.44 }

    WheelHandler { id: wheel; enabled: !topics.unfolded; orientation: Qt.Vertical; onWheel: event => topics.turned(event) }
    WheelHandler { enabled: !topics.unfolded; orientation: Qt.Horizontal; onWheel: event => topics.turned(event) }
    function turned(event) {
        const main = d => Math.abs(d.x) > Math.abs(d.y) ? d.x : d.y
        const pixels = main(event.pixelDelta), angle = main(event.angleDelta)
        if (pixels !== 0) slideBy(-pixels)                 // a touchpad: exactly what the fingers do
        else slideTo(slide.target - angle * (Math.abs(angle) < 120 ? 1.2 : 2.4))
    }
    DragHandler {
        enabled: !topics.unfolded
        target: null
        yAxis.enabled: false
        property real from: 0
        onActiveChanged: if (active) from = slide.value; else topics.leave(-centroid.velocity.x)
        onActiveTranslationChanged: if (active) slide.jump(Math.max(0, Math.min(topics.furthest, from - activeTranslation.x)))
    }

    // ---- the chips. On the one line they fade out under the arrows. Unfolding, what shows of it glides away together,
    // as far as it stays one line: the one in its middle. All others go out here and come up in their places, so that
    // no word ever crosses another.
    readonly property real gliding: {
        const c = plan.chips.find(c => c.at + c.own > slide.value + shownWidth / 2)
        return c ? c.y : 0
    }
    Item {
        id: strip
        readonly property real cutLeft: 20 * before.shown * (1 - topics.spread)
        readonly property real cutRight: 20 * after.shown * (1 - topics.spread)
        x: cutLeft
        width: topics.mix(topics.shownWidth, topics.width, topics.spread) - cutLeft - cutRight
        height: topics.height
        layer.enabled: topics.spread < 0.99
        layer.effect: ShaderEffect {
            fragmentShader: Qt.resolvedUrl("shaders/edgefade.frag.qsb")
            readonly property real share: 44 * (1 - topics.spread) / Math.max(1, strip.width)
            property vector4d fade: Qt.vector4d(share * before.shown, 0, share * after.shown, 0)
        }

        Rectangle {        // the one you picked: on the line it slides over from the last one
            readonly property Item chip: topics.current ? chips.itemAt(topics.currentIndex) : null
            readonly property real behind: chip ? (leftEdge.value - chip.place.at) * (1 - topics.spread) : 0
            readonly property real ahead: chip ? (rightEdge.value - chip.place.at - chip.place.own) * (1 - topics.spread) : 0
            visible: chip !== null
            opacity: chip ? chip.opacity : 0
            x: chip ? chip.x + behind : 0
            y: chip ? chip.y + 2 : 0
            width: chip ? Math.max(0, chip.width + ahead - behind) : 0
            height: 30
            radius: 15
            color: Qt.rgba(1, 1, 1, 0.17)
            border.width: 1
            border.color: Qt.rgba(1, 1, 1, 0.26)
        }
        Repeater {
            id: chips
            model: topics.model
            Item {
                id: chip
                required property var modelData
                required property int index
                readonly property bool chosen: modelData[1] === topics.currentKey
                readonly property real natural: Math.ceil(bold.advanceWidth) + 26      // the same whether chosen or not
                readonly property var place: topics.plan.chips[index] || { at: 0, own: natural, x: 0, w: natural, y: 0 }
                readonly property real online: place.at - slide.value
                readonly property bool glides: place.y === topics.gliding && online + place.own > 0 && online < topics.shownWidth
                readonly property bool there: !glides && topics.spread > 0.25      // gone from the line, coming up in its place
                x: (glides ? topics.mix(online, place.x, topics.spread) : there ? place.x + 24 * (1 - topics.spread) : online) - strip.x
                y: topics.base + place.y * (glides ? topics.spread : there ? topics.mix(0.7, 1, topics.spread) : 0)
                width: topics.mix(place.own, place.w, topics.spread)
                height: topics.line
                opacity: glides ? 1 : Math.max(0, Math.min(1, there ? (topics.spread - 0.45) * 2.2 : 1 - topics.spread * 5))
                visible: opacity > 0 && x < strip.width && x + width > 0
                TextMetrics { id: bold; text: chip.modelData[0]; font.family: text.font.family; font.pixelSize: 13; font.weight: Font.DemiBold }
                Rectangle {
                    y: 2
                    width: parent.width; height: 30
                    radius: 15
                    visible: !chip.chosen
                    color: Qt.rgba(1, 1, 1, hit.pressed ? 0.2 : hit.containsMouse ? 0.12 : 0.06 * topics.spread)
                    Behavior on color { enabled: !topics.moving; ColorAnimation { duration: 120 * Kirigami.Units.longDuration / 200 } }
                }
                Label {
                    id: text
                    anchors.centerIn: parent
                    text: chip.modelData[0]
                    px: 13
                    font.weight: chip.chosen ? Font.DemiBold : Font.Medium
                    level: chip.chosen ? 1 : hit.containsMouse ? 0.95 : topics.mix(0.72, 0.84, topics.spread)
                }
                MouseArea {
                    id: hit
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: { topics.unfolded = false; topics.picked(chip.modelData) }      // not on the press: that may start a drag
                }
                Accessible.role: Accessible.Button
                Accessible.name: chip.modelData[0]
            }
        }
    }

    // ---- the arrows, there while there is more that way. At the end one stays, dimmed, until the pointer leaves it:
    // the next press would pick the topic under it.
    component Arrow: GlassButton {
        property bool more: false
        property int way: 1
        readonly property real shown: more ? opacity : 0
        scene: topics.scene
        size: 28
        glyph: 14
        y: topics.base + 3
        enabled: (more || hovered) && topics.spread < 0.3
        opacity: !enabled ? 0 : more ? 1 : 0.4
        visible: opacity > 0
        Behavior on opacity { NumberAnimation { duration: 160 * Kirigami.Units.longDuration / 200 } }
        onClicked: if (more) topics.page(way)
    }
    Arrow { id: before; way: -1; more: slide.target > 1; x: 1; icon: "go-previous-symbolic"; tip: "Earlier topics" }
    Arrow { id: after; more: slide.target < topics.furthest - 1; x: topics.shownWidth - width - 1; icon: "go-next-symbolic"; tip: "More topics" }

    // ---- all of them, and back
    Rectangle {
        id: all
        anchors.right: parent.right
        y: topics.base + 2
        width: Math.ceil(allRow.implicitWidth) + 22
        height: 30
        radius: 15
        color: Qt.rgba(1, 1, 1, allHit.pressed ? 0.26 : allHit.containsMouse ? 0.2 : 0.1)
        Behavior on color { ColorAnimation { duration: 120 * Kirigami.Units.longDuration / 200 } }
        Row {
            id: allRow
            anchors.centerIn: parent
            spacing: 5
            Label { anchors.verticalCenter: parent.verticalCenter; text: "All " + topics.model.length; level: 0.92 }
            Kirigami.Icon {
                anchors.verticalCenter: parent.verticalCenter
                width: 14; height: 14
                source: "go-down-symbolic"
                isMask: true
                color: "white"
                rotation: (topics.upwards ? 180 : 0) + 180 * topics.spread
            }
        }
        MouseArea {
            id: allHit
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: topics.unfolded = !topics.unfolded
        }
        Accessible.role: Accessible.Button
        Accessible.name: topics.unfolded ? "Fewer topics" : "All topics"
    }
}
