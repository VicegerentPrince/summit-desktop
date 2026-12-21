import QtQuick
import QtQuick.Window
import "glyphs.js" as Glyphs

// Kirigami.Icon, as the gallery uses it: a symbolic icon by its freedesktop name, drawn as the matching
// Windows 11 (Fluent) glyph. The glyph's path is rasterised by Qt's SVG reader at the exact device-pixel size,
// so it is crisp at any display scale, and each glyph, colour and size is drawn once and then cached.
Item {
    id: icon
    property var source: ""
    property bool isMask: false     // symbolic icons are drawn in `color` either way
    property color color: "white"
    property bool active: false     // Kirigami's hover state; the glyphs need none

    implicitWidth: 16
    implicitHeight: 16

    readonly property string glyph: Glyphs.path(String(source))
    readonly property real dpr: Window.window ? Window.window.devicePixelRatio : Screen.devicePixelRatio

    Image {
        anchors.fill: parent
        visible: icon.glyph !== "" && icon.width > 0
        asynchronous: false
        smooth: true
        sourceSize.width: Math.max(1, Math.ceil(icon.width * icon.dpr))
        sourceSize.height: Math.max(1, Math.ceil(icon.height * icon.dpr))
        source: icon.glyph === "" ? "" : "data:image/svg+xml;utf8," + encodeURIComponent(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ' + Glyphs.size + ' ' + Glyphs.size + '">'
            + '<path fill="rgb(' + Math.round(icon.color.r * 255) + ',' + Math.round(icon.color.g * 255) + ','
            + Math.round(icon.color.b * 255) + ')" fill-opacity="' + icon.color.a + '" d="' + icon.glyph + '"/></svg>')
    }
}
