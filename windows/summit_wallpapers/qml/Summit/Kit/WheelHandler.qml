import QtQuick as Q

// Kirigami.WheelHandler, for the gallery's grid: each notch of a mouse wheel glides one step, a touchpad
// follows the fingers exactly, and quick notches add up instead of restarting.
Q.Item {
    id: root
    property Q.Flickable target: null
    property bool filterMouseEvents: false      // Kirigami's; mouse drags stay with the Flickable here
    property bool keyNavigationEnabled: false
    property real verticalStepSize: 20
    property real horizontalStepSize: 20

    visible: false
    width: 0
    height: 0

    property real aim: 0

    function clampY(y) {
        const f = root.target
        const top = f.originY - f.topMargin
        const bottom = Math.max(top, f.originY + f.contentHeight + f.bottomMargin - f.height)
        return Math.max(top, Math.min(bottom, y))
    }

    Q.NumberAnimation {
        id: glide
        target: root.target
        property: "contentY"
        duration: 260 * Units.longDuration / 200
        easing.type: Q.Easing.OutCubic
    }

    Q.WheelHandler {
        parent: root.target ? root.target : root
        enabled: root.target !== null
        acceptedDevices: Q.PointerDevice.Mouse | Q.PointerDevice.TouchPad
        orientation: Qt.Vertical
        onWheel: event => {
            const f = root.target
            if (event.pixelDelta.y !== 0) {               // a touchpad: follow it, no glide
                glide.stop()
                f.contentY = root.clampY(f.contentY - event.pixelDelta.y)
            } else {
                root.aim = root.clampY((glide.running ? root.aim : f.contentY)
                                       - event.angleDelta.y / 120 * root.verticalStepSize)
                glide.stop()
                glide.from = f.contentY
                glide.to = root.aim
                glide.start()
            }
            event.accepted = true
        }
    }
}
