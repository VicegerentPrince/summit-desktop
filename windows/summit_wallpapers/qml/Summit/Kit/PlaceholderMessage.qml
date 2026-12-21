import QtQuick
import QtQuick.Controls as C

// PlasmaExtras.PlaceholderMessage: what an empty view says, and the one thing to do about it.
Column {
    id: message
    property string iconName: ""
    property string text: ""
    property string explanation: ""
    property C.Action helpfulAction: null

    spacing: 10

    Icon {
        anchors.horizontalCenter: parent.horizontalCenter
        width: 44
        height: 44
        source: message.iconName
        color: Qt.rgba(1, 1, 1, 0.55)
        visible: message.iconName !== ""
    }
    Text {
        width: message.width
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.WordWrap
        text: message.text
        color: Qt.rgba(1, 1, 1, 0.95)
        font.family: Theme.defaultFont.family
        font.pixelSize: 18
        font.weight: Font.DemiBold
    }
    Text {
        width: message.width
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.WordWrap
        text: message.explanation
        visible: text !== ""
        color: Qt.rgba(1, 1, 1, 0.68)
        font.family: Theme.defaultFont.family
        font.pixelSize: 13
    }
    Item {
        width: message.width
        height: 44
        visible: message.helpfulAction !== null && message.helpfulAction.enabled
        Rectangle {
            id: button
            anchors.centerIn: parent
            width: label.implicitWidth + 40
            height: 34
            radius: 17
            color: Qt.rgba(1, 1, 1, hit.containsMouse ? 0.2 : 0.12)
            scale: hit.pressed ? 0.95 : 1
            Behavior on scale { NumberAnimation { duration: 90 * Units.longDuration / 200 } }
            Text {
                id: label
                anchors.centerIn: parent
                text: message.helpfulAction ? message.helpfulAction.text : ""
                color: "white"
                font.family: Theme.defaultFont.family
                font.pixelSize: 13
                font.weight: Font.DemiBold
            }
            MouseArea {
                id: hit
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: message.helpfulAction.trigger()
            }
        }
    }
}
