pragma Singleton
import QtQuick
import Summit.Native

// Kirigami.Theme, as the gallery uses it. The highlight is the accent shade Windows fills its own switches and
// buttons with (Light2 in dark mode, Dark1 in light), so the ring around the wallpaper in use matches them,
// and it changes, with the ring's colour animation, whenever the Windows accent does.
QtObject {
    readonly property color highlightColor: Backend.accent
    readonly property color highlightedTextColor: Backend.accentText
    readonly property color textColor: Backend.dark ? "#ffffff" : "#1b1b1b"
    readonly property color backgroundColor: Backend.dark ? "#202020" : "#f3f3f3"
    readonly property font defaultFont: Qt.font({ family: Backend.fontFamily, pointSize: 10 })
}
