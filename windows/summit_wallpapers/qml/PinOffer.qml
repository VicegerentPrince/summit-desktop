import QtQuick
import Summit.Native
import Summit.Kit as Kirigami
import "gallery"

// A button for Summit on the taskbar, offered until that is answered. No app can put itself there: "Pin" has Windows
// ask the user, beside the clock, and the Yes there does it. It takes the toast's place, but the toast comes first.
Item {
    id: offer
    required property var app
    required property Item scene
    property real bottomGap: 16

    property bool ready: false              // the pictures first: it rises a moment after the gallery
    readonly property bool showing: ready && app.toastText === "" && (Backend.offerPin || Backend.askingToPin)
    width: row.width + 28
    height: 44
    anchors.horizontalCenter: parent.horizontalCenter
    anchors.bottom: parent.bottom
    anchors.bottomMargin: bottomGap - (1 - rise.value) * 60
    opacity: Math.min(1, rise.value * 1.6)
    visible: rise.value > 0.01

    Spring { id: rise; target: offer.showing ? 1 : 0; response: 0.44; damping: offer.showing ? 0.82 : 1 }
    Timer { interval: 1200; running: offer.app.open; onTriggered: offer.ready = true }
    Connections { target: offer.app; function onOpenChanged() { offer.ready = false } }

    component Press: MouseArea {
        anchors.fill: parent
        enabled: offer.showing
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
    }

    Glass {
        anchors.fill: parent
        source: offer.scene
        tintAlpha: 0.32
    }
    Row {
        id: row
        anchors.centerIn: parent
        spacing: 12
        Kirigami.Icon {
            anchors.verticalCenter: parent.verticalCenter
            width: 16; height: 16
            source: "pin"
            isMask: true
            color: "white"
        }
        Label {
            anchors.verticalCenter: parent.verticalCenter
            text: Backend.askingToPin ? "Say Yes to Windows" : "Keep Summit on your taskbar"
        }
        Rectangle {
            id: pin
            anchors.verticalCenter: parent.verticalCenter
            visible: !Backend.askingToPin
            width: pinText.implicitWidth + 28
            height: 30
            radius: 15
            color: Qt.rgba(1, 1, 1, pinHit.containsMouse ? 0.3 : 0.2)
            scale: pinHit.pressed ? 0.94 : 1
            Behavior on scale { NumberAnimation { duration: 90 * Kirigami.Units.longDuration / 200 } }
            Label { id: pinText; anchors.centerIn: parent; text: "Pin"; font.weight: Font.DemiBold }
            Press { id: pinHit; onClicked: Backend.pin() }
            Accessible.role: Accessible.Button
            Accessible.name: "Pin Summit to the taskbar"
            Accessible.onPressAction: Backend.pin()
        }
        Item {
            anchors.verticalCenter: parent.verticalCenter
            visible: !Backend.askingToPin
            width: 24; height: 30
            Kirigami.Icon {
                anchors.centerIn: parent
                width: 14; height: 14
                source: "window-close-symbolic"
                isMask: true
                color: "white"
                opacity: closeHit.containsMouse ? 1 : 0.7
            }
            Press { id: closeHit; onClicked: Backend.dropPinOffer() }
            Accessible.role: Accessible.Button
            Accessible.name: "No button on the taskbar"
            Accessible.onPressAction: Backend.dropPinOffer()
        }
    }
}
