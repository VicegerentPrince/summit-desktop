import QtQuick
import QtQuick.Effects

// Kirigami.ShadowedImage, as the gallery's tiles use it: a picture cropped to a rounded rectangle, with a
// border and a soft shadow. One small shader does the corners and the border straight from the picture's own
// texture, so a tile costs no extra layer however many are on screen.
Item {
    id: root
    property url source
    property alias fillMode: picture.fillMode
    property alias asynchronous: picture.asynchronous
    property alias sourceSize: picture.sourceSize
    readonly property alias status: picture.status
    property real radius: 0
    property color color: "transparent"

    component ShadowGroup: QtObject {
        property real size: 0
        property real xOffset: 0
        property real yOffset: 0
        property color color: Qt.rgba(0, 0, 0, 0.3)
    }
    component BorderGroup: QtObject {
        property real width: 0
        property color color: "transparent"
    }
    readonly property ShadowGroup shadow: ShadowGroup {}
    readonly property BorderGroup border: BorderGroup {}

    RectangularShadow {
        anchors.fill: parent
        visible: root.shadow.size > 0 && picture.status === Image.Ready
        radius: root.radius
        blur: root.shadow.size
        offset: Qt.vector2d(root.shadow.xOffset, root.shadow.yOffset)
        color: root.shadow.color
    }
    Rectangle {
        anchors.fill: parent
        radius: root.radius
        color: root.color
        visible: root.color.a > 0
    }
    // Windows lets nobody read a picture while it is still being copied into the library: look again after 1, 2, 4 and
    // 8 seconds. The number after the ? makes it a new address for the same file.
    property int looks: 0
    onSourceChanged: { again.stop(); looks = 0 }
    Timer {
        id: again
        interval: 1000 << root.looks
        onTriggered: root.looks++
    }
    Image {
        id: picture
        anchors.fill: parent
        visible: false              // drawn by the shader below
        source: root.looks > 0 ? root.source + "?" + root.looks : root.source
        onStatusChanged: if (status === Image.Error && root.looks < 4 && /^file:/.test(root.source)) again.start()
    }
    ShaderEffect {
        anchors.fill: parent
        visible: picture.status === Image.Ready
        property var source: picture
        property size size: Qt.size(width, height)
        property real radius: Math.min(root.radius, width / 2, height / 2)
        property real borderWidth: root.border.width
        property color borderColor: root.border.color
        property real dpr: Window.window ? Window.window.devicePixelRatio : 1
        // the part of the picture that covers the tile, centred (PreserveAspectCrop)
        readonly property real pictureAspect: picture.implicitHeight > 0 ? picture.implicitWidth / picture.implicitHeight : 1
        readonly property real tileAspect: height > 0 ? width / height : 1
        property vector2d cropScale: pictureAspect > tileAspect ? Qt.vector2d(tileAspect / pictureAspect, 1)
                                                                : Qt.vector2d(1, pictureAspect / tileAspect)
        fragmentShader: Qt.resolvedUrl("shaders/rounded.frag.qsb")
    }
}
