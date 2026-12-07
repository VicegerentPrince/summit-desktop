import QtQuick
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami

// A round button on the card. On the glass it is a faint disc of the card's own text colour; over a
// picture it is a dark disc with a white icon, so it reads on any photograph.
Item {
    id: b
    property string icon
    property string tip
    property real size: 24
    property color tone: "white"
    property bool overPicture: false
    signal pressed()
    signal clicked()

    width: size
    height: size
    Accessible.role: Accessible.Button
    Accessible.name: tip
    Accessible.onPressAction: b.clicked()

    scale: hit.pressed ? 0.9 : 1
    Behavior on scale { NumberAnimation { duration: (hit.pressed ? 70 : 220) * Kirigami.Units.longDuration / 200; easing.type: Easing.OutCubic } }

    Rectangle {
        anchors.fill: parent
        radius: width / 2
        color: b.overPicture ? Qt.rgba(0, 0, 0, hit.pressed ? 0.6 : (hit.containsMouse ? 0.5 : 0.38))
                             : Qt.rgba(b.tone.r, b.tone.g, b.tone.b, hit.pressed ? 0.3 : (hit.containsMouse ? 0.22 : 0.12))
        border.width: b.overPicture ? 1 : 0
        border.color: Qt.rgba(1, 1, 1, 0.14)
        Behavior on color { ColorAnimation { duration: 120 * Kirigami.Units.longDuration / 200 } }
    }
    Kirigami.Icon {
        anchors.centerIn: parent
        width: Math.round(b.size * 0.58)
        height: width
        source: b.icon
        isMask: true
        color: b.overPicture ? "white" : b.tone
    }
    MouseArea {
        id: hit
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onPressed: b.pressed()
        onClicked: b.clicked()
    }
    QQC2.ToolTip.text: b.tip
    QQC2.ToolTip.visible: hit.containsMouse && b.tip !== ""
    QQC2.ToolTip.delay: Kirigami.Units.toolTipDelay
}
