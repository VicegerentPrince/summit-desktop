pragma Singleton
import QtQuick
import Summit.Native

// Kirigami.Units, as the gallery uses them. Plasma scales its durations with its animation-speed slider and
// makes them instant when animations are off. Here Windows' "Animation effects" switch does the same, unless
// Summit's own Motion setting says otherwise. 200 ms is Plasma's default long duration; the springs scale by it.
QtObject {
    readonly property bool animate: Backend.animate
    readonly property int veryShortDuration: animate ? 50 : 1
    readonly property int shortDuration: animate ? 100 : 1
    readonly property int longDuration: animate ? 200 : 1
    readonly property int veryLongDuration: animate ? 400 : 1
    readonly property int gridUnit: 18
    readonly property int smallSpacing: 4
    readonly property int largeSpacing: 8
}
