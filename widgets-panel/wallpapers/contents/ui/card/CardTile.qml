import QtQuick
import org.kde.kirigami as Kirigami

// One picture on the card. It answers the press on the way down and lifts under the pointer. A picture
// that had to load fades in; one that comes straight from memory just appears, so stepping never flickers.
Item {
    id: t
    property url picture
    property url fallback
    property real radius: 14
    property size decodeSize: Qt.size(400, 225)     // pixels to decode: enough to cover the tile, no more
    property color tone: Qt.rgba(1, 1, 1, 0.08)     // the place a picture takes while it loads
    // A picture beside the one in use recedes under a veil of the card's own colour. It stays opaque:
    // dimmed by transparency, it would show whatever lies behind the card through it.
    property real shade: 0
    property color shadeColor: "black"
    signal pressed()
    signal clicked()

    readonly property alias hovered: hit.containsMouse
    readonly property double born: Date.now()
    readonly property bool ready: image.status === Image.Ready

    Item {
        id: face
        anchors.fill: parent
        scale: hit.pressed ? 0.97 : (hit.containsMouse ? 1.025 : 1)
        Behavior on scale { NumberAnimation { duration: (hit.pressed ? 80 : 240) * Kirigami.Units.longDuration / 200; easing.type: Easing.OutCubic } }

        Rectangle {
            anchors.fill: parent
            radius: t.radius
            color: t.tone
            visible: image.opacity < 1
        }
        Kirigami.ShadowedImage {
            id: image
            anchors.fill: parent
            radius: t.radius
            fillMode: Image.PreserveAspectCrop
            asynchronous: true
            sourceSize.width: t.decodeSize.width
            sourceSize.height: t.decodeSize.height
            source: t.picture
            color: "transparent"
            opacity: 0
            shadow.size: hit.containsMouse ? 16 : 9
            shadow.yOffset: hit.containsMouse ? 5 : 3
            shadow.color: Qt.rgba(0, 0, 0, hit.containsMouse ? 0.42 : 0.3)
            // a hairline of light, so a dark picture still has an edge on dark glass
            border.width: 1
            border.color: Qt.rgba(1, 1, 1, 0.1)

            Behavior on opacity {
                enabled: Date.now() - t.born > 70
                NumberAnimation { duration: 240 * Kirigami.Units.longDuration / 200; easing.type: Easing.OutCubic }
            }
            onStatusChanged: {
                if (status === Image.Ready) opacity = 1
                else if (status === Image.Error && t.fallback != "" && source != t.fallback) source = t.fallback
            }
        }
        // drawn by the same shader as the picture, so the two edges match to the pixel
        Kirigami.ShadowedRectangle {
            anchors.fill: parent
            radius: t.radius
            color: t.shadeColor
            opacity: t.shade
            visible: opacity > 0
        }
    }
    MouseArea {
        id: hit
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onPressed: t.pressed()
        onClicked: t.clicked()
    }
}
