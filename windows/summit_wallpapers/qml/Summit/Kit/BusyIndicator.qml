import QtQuick
import QtQuick.Shapes

// PlasmaComponents.BusyIndicator: a Windows 11 style progress ring, an arc that runs and stretches.
// It keeps turning with animations off: it says something is still happening.
Item {
    id: ring
    property bool running: false
    implicitWidth: 28
    implicitHeight: 28
    visible: running
    readonly property real thickness: Math.max(2, width / 11)

    Shape {
        id: arcShape
        anchors.fill: parent
        preferredRendererType: Shape.CurveRenderer
        property real sweep: 90
        ShapePath {
            strokeColor: "white"
            strokeWidth: ring.thickness
            fillColor: "transparent"
            capStyle: ShapePath.RoundCap
            PathAngleArc {
                centerX: ring.width / 2
                centerY: ring.height / 2
                radiusX: ring.width / 2 - ring.thickness
                radiusY: ring.height / 2 - ring.thickness
                startAngle: -90
                sweepAngle: arcShape.sweep
            }
        }
        SequentialAnimation on sweep {
            running: ring.running
            loops: Animation.Infinite
            NumberAnimation { from: 30; to: 250; duration: 700; easing.type: Easing.InOutSine }
            NumberAnimation { from: 250; to: 30; duration: 700; easing.type: Easing.InOutSine }
        }
        RotationAnimator on rotation {
            running: ring.running
            from: 0
            to: 360
            duration: 1100
            loops: Animation.Infinite
        }
    }
}
