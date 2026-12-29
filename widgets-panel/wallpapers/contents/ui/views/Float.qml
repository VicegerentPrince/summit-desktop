import QtQuick
import org.kde.kirigami as Kirigami
import "../gallery"

// Version B: the pictures run edge to edge under the glass, the way Apple uses it: the controls float over
// the content, and what scrolls beneath them bends in their rims. The slab draws the gallery itself.
FocusScope {
    id: v
    required property var app
    required property Item desk
    property bool morphing: false

    readonly property Item slabSource: scene
    readonly property Item toastScene: scene
    readonly property real toastGap: 78
    readonly property real slabTint: 0
    readonly property real slabFrost: 0
    readonly property real slabMagnify: 0
    readonly property real slabVibrancy: 1
    readonly property real slabShade: 0
    readonly property real slabLegibility: 0

    readonly property int tab: app ? app.tab : 0
    property bool scrolledDown: false
    property real lastY: 0

    function opened() {
        if (!app) return
        (tab === 0 ? library : discover).view.forceActiveFocus()
        library.showCurrent()
        scrolledDown = false
        topics.fold()
    }
    onTabChanged: {
        topics.unfolded = false
        scrolledDown = false
        lastY = (tab === 0 ? library : discover).view.contentY
    }
    // going down gives the pictures more room, going back up brings the labels back
    function scrolled(y) {
        if (Math.abs(y - lastY) < 6) return
        scrolledDown = y > lastY && y > 40 && !library.placing
        lastY = y
    }

    Spring { id: page; target: v.tab; response: 0.46 }
    Spring { id: bar; target: v.tab; response: 0.44; damping: 0.88 }

    Keys.onEscapePressed: event => { event.accepted = topics.unfolded; topics.unfolded = false }
    Keys.onPressed: event => {
        if (event.key === Qt.Key_Tab) { app.tab = 1 - app.tab; event.accepted = true; return }
        if (event.text.length === 1 && event.text > " " && !(event.modifiers & Qt.ControlModifier)) {
            app.tab = 1
            search.type(event.text)
            event.accepted = true
        }
    }

    // ---- everything the glass refracts
    Item {
        id: content
        anchors.fill: parent
        Rectangle { anchors.fill: parent; color: "#0b0d11" }
        Gallery {
            id: library
            anchors.fill: parent
            x: -page.value * 90
            opacity: 1 - page.value
            visible: opacity > 0.01 && v.app !== null
            app: v.app
            mode: 0
            scene: v.desk
            veil: -0.3
            columns: 3
            gap: 3
            radius: 4
            lift: 1.015
            marksLow: true
            markLayer: marksAbove
            insetTop: 0; insetBottom: 76
            onMoved: y => v.scrolled(y)
        }
        Gallery {
            id: discover
            anchors.fill: parent
            x: (1 - page.value) * 90
            opacity: page.value
            visible: opacity > 0.01 && v.app !== null
            app: v.app
            mode: 1
            scene: v.desk
            veil: -0.3
            columns: 3
            gap: 3
            radius: 4
            lift: 1.015
            marksLow: true
            markLayer: marksAbove
            insetTop: 0; insetBottom: 76
            onMoved: y => v.scrolled(y)
        }
        // the scroll edges: a soft fall into shadow, only where the controls float
        Rectangle {
            width: parent.width; height: 132
            gradient: Gradient {
                GradientStop { position: 0; color: Qt.rgba(0, 0, 0, 0.74) }
                GradientStop { position: 0.55; color: Qt.rgba(0, 0, 0, 0.44) }
                GradientStop { position: 1; color: "transparent" }
            }
        }
        Rectangle {
            anchors.bottom: parent.bottom
            width: parent.width; height: 110
            gradient: Gradient {
                GradientStop { position: 0; color: "transparent" }
                GradientStop { position: 1; color: Qt.rgba(0, 0, 0, 0.55) }
            }
        }
    }
    Scene {
        id: scene
        anchors.fill: parent
        sourceItem: content
        tracking: v.morphing || tabs.moving || search.moving || bar.moving
    }

    // ---- the corner marks of the pictures, above the glass: its rim bends the pictures, not their marks
    Item {
        id: marksAbove
        anchors.fill: parent
    }

    // ---- a press beside the unfolded topics folds them, and does nothing else
    MouseArea {
        anchors.fill: parent
        enabled: topics.unfolded
        onPressed: topics.unfolded = false
    }

    // ---- title, floating
    Column {
        x: 28; y: 20
        spacing: 1
        Label {
            px: 24
            font.weight: Font.Bold
            text: !v.app ? "" : v.app.discover.custom && v.tab === 1 ? v.app.discover.query : v.tab === 0 ? "Library" : "Discover"
        }
        Label {
            level: 0.76
            px: 13
            text: !v.app ? "" : v.tab === 0 ? v.app.files.count + (v.app.files.count === 1 ? " picture" : " pictures")
                : v.app.discover.summary
        }
    }

    // ---- top right
    Row {
        anchors.right: parent.right
        anchors.rightMargin: 20
        y: 20
        spacing: 8
        layoutDirection: Qt.RightToLeft
        GlassButton { visible: v.tab === 0; scene: scene; icon: "folder-open-symbolic"; tip: "Open the folder"
                      onClicked: Qt.openUrlExternally(v.app.library) }
        GlassButton { visible: v.tab === 0; scene: scene; icon: "media-playlist-shuffle-symbolic"; tip: "Shuffle"
                      onClicked: v.app.run("random", "random") }
        SearchField {
            id: search
            visible: v.tab === 1
            scene: scene
            collapsible: true
            openWidth: 300
            onAccepted: text => v.app.discover.load(text, true)
            onCleared: v.app.discover.load(v.app.discover.topic, false)
        }
    }

    // ---- the bar: tabs, and the topics flowing out of them on Discover
    Item {
        id: dock
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 18
        anchors.horizontalCenter: parent.horizontalCenter
        height: 42
        width: tabs.width + bar.value * (topicBar.fullWidth + 10)

        Segmented {
            id: tabs
            scene: scene
            iconsOnly: v.scrolledDown
            currentIndex: v.tab
            model: [{ text: "Library", icon: "folder-pictures-symbolic" }, { text: "Discover", icon: "globe-symbolic" }]
            onPicked: index => { v.app.tab = index; (index === 0 ? library : discover).view.forceActiveFocus() }
        }
        Item {
            id: topicBar
            readonly property real fullWidth: Math.min(v.width - 56 - tabs.width - 10, 668)
            x: tabs.width + 10 * bar.value
            anchors.bottom: parent.bottom          // unfolding, it grows up over the pictures
            width: Math.max(0.1, bar.value * fullWidth)
            height: topics.height + 8
            visible: bar.value > 0.02
            opacity: Math.min(1, bar.value * 1.5)
            Glass {
                anchors.fill: parent
                source: scene
                radius: 21 + 3 * topics.spread
                tintAlpha: 0.2 + 0.14 * topics.spread
                frost: 2.6 + 0.6 * topics.spread
            }
            Topics {
                id: topics
                x: 6; y: 4
                width: topicBar.fullWidth - 12
                upwards: true
                scene: scene
                opacity: Math.max(0, (bar.value - 0.5) * 2)
                currentKey: v.app ? v.app.discover.chosen : ""
                model: v.app ? v.app.discover.topics : []
                onPicked: chip => { search.text = ""; v.app.discover.load(chip[1], false) }
            }
        }
    }
}
