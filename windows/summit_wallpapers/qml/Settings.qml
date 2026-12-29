import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Summit.Native
import Summit.Kit as Kit
import "gallery" as Gallery

// Summit Wallpapers' settings, laid out like Windows 11's own Settings: cards with an icon, a title, one line of
// plain explanation and the control on the right. It covers the Plasma widget's Gallery, Discover, General and
// Credits pages, plus what Windows adds: the lock screen, the shortcut, motion, start-up and updates.
ApplicationWindow {
    id: settings
    title: "Summit Wallpapers settings"
    width: 720
    height: 820
    minimumWidth: 560
    minimumHeight: 520
    visible: false
    color: Backend.dark ? "#202020" : "#f3f3f3"

    onVisibleChanged: if (visible) Backend.prepareSettingsWindow(settings)
    onActiveChanged: if (active) { Backend.refresh_theme(); Backend.look_at_taskbar() }     // back from Windows' own Settings, perhaps

    readonly property color ink: Backend.dark ? "#ffffff" : "#1b1b1b"
    readonly property color subtle: Backend.dark ? Qt.rgba(1, 1, 1, 0.72) : Qt.rgba(0, 0, 0, 0.62)
    readonly property color cardColor: Backend.dark ? "#2b2b2b" : "#fbfbfb"
    readonly property color cardLine: Backend.dark ? "#1c1c1c" : "#e5e5e5"
    readonly property string fontFamily: Backend.fontFamily

    component Heading: Text {
        Layout.fillWidth: true
        Layout.topMargin: 18
        Layout.bottomMargin: 2
        color: settings.ink
        font.family: settings.fontFamily
        font.pixelSize: 14
        font.weight: Font.DemiBold
    }

    // one setting: icon, title, explanation, and its control on the right
    component Card: Rectangle {
        id: card
        property string glyph
        property string title
        property string note
        default property alias control: slot.data
        Layout.fillWidth: true
        implicitHeight: Math.max(68, texts.implicitHeight + 30)
        radius: 6
        color: settings.cardColor
        border.color: settings.cardLine
        RowLayout {
            anchors.fill: parent
            anchors.leftMargin: 18
            anchors.rightMargin: 18
            spacing: 16
            Kit.Icon {
                Layout.preferredWidth: 20
                Layout.preferredHeight: 20
                source: card.glyph
                color: settings.ink
            }
            ColumnLayout {
                id: texts
                Layout.fillWidth: true
                spacing: 2
                Text {
                    Layout.fillWidth: true
                    text: card.title
                    color: settings.ink
                    wrapMode: Text.WordWrap
                    font.family: settings.fontFamily
                    font.pixelSize: 14
                }
                Text {
                    Layout.fillWidth: true
                    visible: card.note !== ""
                    text: card.note
                    color: settings.subtle
                    wrapMode: Text.WordWrap
                    font.family: settings.fontFamily
                    font.pixelSize: 12
                    lineHeight: 1.1
                }
            }
            Row {
                id: slot
                spacing: 10
            }
        }
    }

    // the sketches of the gallery's three looks, after the Plasma widget's Gallery page
    component Part: Rectangle {
        property real tone: 0.2
        color: Qt.rgba(settings.ink.r, settings.ink.g, settings.ink.b, tone)
    }
    component Floating: Rectangle {
        color: Qt.rgba(settings.cardColor.r, settings.cardColor.g, settings.cardColor.b, 0.85)
        border.width: 1
        border.color: Qt.rgba(settings.ink.r, settings.ink.g, settings.ink.b, 0.45)
    }
    component Look: ColumnLayout {
        id: look
        property int value
        property string name
        default property alias sketch: sheet.data
        readonly property bool chosen: Backend.galleryStyle === value
        Layout.fillWidth: true
        Layout.preferredWidth: 1
        spacing: 8
        Rectangle {
            id: sheet
            Layout.fillWidth: true
            Layout.preferredHeight: width * 664 / 964
            radius: height * 0.1
            color: Qt.rgba(settings.ink.r, settings.ink.g, settings.ink.b, 0.05)
            border.width: look.chosen ? 2 : 1
            border.color: look.chosen ? Kit.Theme.highlightColor : Qt.rgba(settings.ink.r, settings.ink.g, settings.ink.b, 0.15)
            MouseArea { z: 2; anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: Backend.setGalleryStyle(look.value) }
        }
        RadioButton {
            Layout.alignment: Qt.AlignHCenter
            text: look.name
            checked: look.chosen
            onToggled: Backend.setGalleryStyle(look.value)
        }
    }

    ScrollView {
        id: scroller
        anchors.fill: parent
        contentWidth: availableWidth

        ColumnLayout {
            width: scroller.availableWidth
            spacing: 4

            // ---- who we are
            RowLayout {
                Layout.fillWidth: true
                Layout.leftMargin: 28
                Layout.rightMargin: 28
                Layout.topMargin: 26
                spacing: 16
                Image {
                    Layout.preferredWidth: 52
                    Layout.preferredHeight: 52
                    source: Backend.logoUrl
                    sourceSize: Qt.size(104, 104)
                    smooth: true
                    mipmap: true
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 0
                    Text {
                        text: "Summit Wallpapers"
                        color: settings.ink
                        font.family: "Segoe UI Variable Display"
                        font.pixelSize: 28
                        font.weight: Font.DemiBold
                    }
                    Text {
                        text: "Version " + Backend.version + (Backend.store ? " · updated by the Microsoft Store"
                                                              : Backend.installed ? "" : " · running from source")
                        color: settings.subtle
                        font.family: settings.fontFamily
                        font.pixelSize: 13
                    }
                }
            }

            ColumnLayout {
                Layout.fillWidth: true
                Layout.leftMargin: 28
                Layout.rightMargin: 28
                Layout.bottomMargin: 28
                spacing: 4

                // ---- the gallery
                Heading { text: "Gallery" }
                Rectangle {
                    Layout.fillWidth: true
                    implicitHeight: looks.implicitHeight + 36
                    radius: 6
                    color: settings.cardColor
                    border.color: settings.cardLine
                    ColumnLayout {
                        id: looks
                        anchors.fill: parent
                        anchors.margins: 18
                        spacing: 12
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 16
                            Look {
                                value: 1; name: "Float"
                                Grid {
                                    id: floatSketch
                                    anchors.fill: parent
                                    anchors.margins: 3
                                    columns: 3
                                    spacing: 2
                                    Repeater {
                                        model: 9
                                        Part { width: (floatSketch.width - 4) / 3; height: (floatSketch.height - 4) / 3; radius: 2 }
                                    }
                                }
                                Part { x: parent.width * 0.07; y: parent.height * 0.09; width: parent.width * 0.2; height: parent.height * 0.055; radius: height / 2; tone: 0.75 }
                                Floating {
                                    anchors.horizontalCenter: parent.horizontalCenter
                                    anchors.bottom: parent.bottom
                                    anchors.bottomMargin: parent.height * 0.07
                                    width: parent.width * 0.42; height: parent.height * 0.13; radius: height / 2
                                }
                            }
                            Look {
                                value: 0; name: "Clear"
                                Item {
                                    id: clearSketch
                                    anchors.fill: parent
                                    anchors.margins: parent.width * 0.06
                                    Part { width: parent.width * 0.36; height: parent.height * 0.1; radius: height / 2; tone: 0.3 }
                                    Row {
                                        anchors.right: parent.right
                                        spacing: clearSketch.width * 0.03
                                        Repeater { model: 2; Part { width: clearSketch.height * 0.1; height: width; radius: width / 2; tone: 0.3 } }
                                    }
                                    Grid {
                                        y: parent.height * 0.19
                                        columns: 4
                                        spacing: clearSketch.width * 0.03
                                        Repeater {
                                            model: 12
                                            Part {
                                                width: (clearSketch.width - 3 * clearSketch.width * 0.03) / 4
                                                height: (clearSketch.height * 0.81 - 2 * clearSketch.width * 0.03) / 3
                                                radius: width * 0.1
                                            }
                                        }
                                    }
                                }
                            }
                            Look {
                                value: 2; name: "Stage"
                                Part { anchors.fill: parent; anchors.margins: 3; radius: parent.radius - 3 }
                                Floating { x: parent.width * 0.05; y: parent.height * 0.07; width: parent.width * 0.36; height: parent.height * 0.12; radius: height / 2 }
                                Floating {
                                    id: shelf
                                    x: parent.width * 0.05
                                    width: parent.width * 0.9
                                    anchors.bottom: parent.bottom
                                    anchors.bottomMargin: parent.width * 0.05
                                    height: parent.height * 0.25
                                    radius: height * 0.26
                                    Row {
                                        anchors.centerIn: parent
                                        spacing: shelf.width * 0.025
                                        Repeater {
                                            model: 4
                                            Part { width: (shelf.width * 0.92 - 3 * shelf.width * 0.025) / 4; height: shelf.height * 0.66; radius: height * 0.18; tone: 0.34 }
                                        }
                                    }
                                }
                            }
                        }
                        Text {
                            Layout.fillWidth: true
                            wrapMode: Text.WordWrap
                            color: settings.subtle
                            font.family: settings.fontFamily
                            font.pixelSize: 12
                            text: ["A sheet of clear glass over your desktop, with your pictures as cards on it. Shows the most at once.",
                                   "Pictures run edge to edge, and the glass controls float over them and fold away as you scroll.",
                                   "The picture under your pointer fills the gallery, with a shelf of pictures below. Click to use it."][Backend.galleryStyle] || ""
                        }
                    }
                }

                // ---- Discover
                Heading { text: "Discover" }
                Card {
                    glyph: "globe"
                    title: "Alpha Coders"
                    note: check.answer !== "" ? check.answer
                          : "Looks for more once Wallhaven has shown everything. Needs a free key of your own, sent to Alpha Coders alone."
                    Gallery.KeyCheck { id: check; key: Backend.alphaCodersKey }
                    TextField {
                        id: key
                        width: 170
                        placeholderText: "Paste your key"
                        echoMode: activeFocus ? TextInput.Normal : TextInput.Password
                        text: Backend.alphaCodersKey
                        onEditingFinished: if (text.trim() !== Backend.alphaCodersKey) Backend.setAlphaCodersKey(text)
                    }
                    Button {
                        width: 90
                        text: key.text.trim() === "" ? "Get a key" : "Check"
                        enabled: !check.busy
                        onClicked: {
                            if (key.text.trim() === "") { Backend.openUrl(check.home); return }
                            Backend.setAlphaCodersKey(key.text)
                            check.ask()
                        }
                    }
                }

                // ---- the wallpaper
                Heading { text: "Wallpaper" }
                Card {
                    glyph: "timer"
                    title: "Change automatically"
                    note: "A different wallpaper on a schedule, like Windows Spotlight, from pictures you choose."
                    ComboBox {
                        width: 190
                        textRole: "text"
                        valueRole: "value"
                        model: [{ text: "Never", value: "never" }, { text: "Every hour", value: "hour" },
                                { text: "Every day", value: "day" }, { text: "Each time you sign in", value: "login" }]
                        currentIndex: Math.max(0, indexOfValue(Backend.changeEvery))
                        onActivated: Backend.setChangeEvery(currentValue)
                    }
                }
                Card {
                    visible: Backend.changeEvery !== "never"
                    glyph: "image-sparkle"
                    title: "Pictures to change to"
                    note: Backend.changeFrom === "discover"
                          ? "A new top-rated 4K photo from Wallhaven each time. The last 30 are kept in your library."
                          : "Your library, in random order. Add pictures from Discover or drop your own into the folder."
                    ComboBox {
                        width: 190
                        textRole: "text"
                        valueRole: "value"
                        model: [{ text: "From your library", value: "library" }, { text: "New from Discover", value: "discover" }]
                        currentIndex: Math.max(0, indexOfValue(Backend.changeFrom))
                        onActivated: Backend.setChangeFrom(currentValue)
                    }
                }
                Card {
                    visible: Backend.changeEvery !== "never" && Backend.changeFrom === "library" && Backend.screenCount > 1
                    glyph: "image-multiple"
                    title: "A different picture on each screen"
                    note: "Each change picks one picture per screen from your library."
                    Switch { checked: Backend.eachScreen; onToggled: Backend.setEachScreen(checked) }
                }
                Card {
                    glyph: "star"
                    title: "Favourites"
                    note: "Right-click the tray icon to favourite the wallpaper on your desktop, or never show it again. Shuffles pick favourites three times as often, and favourite daily photos are never deleted."
                }
                Card {
                    glyph: "lock"
                    title: "Lock screen"
                    note: "Show the same picture when the computer is locked."
                    Switch { checked: Backend.lockScreen; onToggled: Backend.setLockScreen(checked) }
                }
                Card {
                    glyph: "image"
                    title: "Full quality"
                    note: "Windows saves wallpapers as JPEG at about 85 % quality, which shows as blur and banding. This hands it a PNG made for your screen, which it leaves alone."
                    Switch { checked: Backend.fullQuality; onToggled: Backend.setFullQuality(checked) }
                }

                // ---- colour
                Heading { visible: Backend.canSetAccent; text: "Colour" }
                Card {
                    id: accentCard
                    // Windows' own automatic accent is on, and the Store version may not turn it off
                    readonly property bool clash: Backend.accentClash && Backend.accentFromWallpaper
                    visible: Backend.canSetAccent
                    glyph: "color"
                    title: "Accent colour from each wallpaper"
                    note: clash ? "Windows picks an accent by itself as well, so the colour changes twice with each picture. Set Accent colour to Manual there to stop that."
                          : "Summit picks the photo's own colour and checks that text stays readable on it in dark and light mode. Turning this off brings back the accent you had."
                    Button { visible: accentCard.clash; text: "Open Colours"; onClicked: Backend.openWindowsSettings("colors") }
                    Rectangle {
                        anchors.verticalCenter: parent.verticalCenter
                        width: 22; height: 22; radius: 11
                        color: Kit.Theme.highlightColor
                        border.color: Qt.rgba(settings.ink.r, settings.ink.g, settings.ink.b, 0.25)
                        Behavior on color { ColorAnimation { duration: 400 * Kit.Units.longDuration / 200 } }
                    }
                    Switch { checked: Backend.accentFromWallpaper; onToggled: Backend.setAccentFromWallpaper(checked) }
                }

                // ---- keyboard and motion
                Heading { text: "Shortcut and motion" }
                Card {
                    glyph: "keyboard"
                    title: "Shortcut for the gallery"
                    note: !Backend.hotkeyWorks ? "Another app already uses " + Backend.hotkey + ". Click and press a different one."
                          : recorder.recording ? "Press the keys you want, like Win + Alt + W. Esc cancels, Backspace turns it off."
                          : "Opens the gallery from anywhere. Click to change it."
                    Button {
                        id: recorder
                        property bool recording: false
                        width: 170
                        text: recording ? "Press a shortcut…" : Backend.hotkey === "Off" ? "Off" : Backend.hotkey.split("+").join(" + ")
                        highlighted: recording
                        onClicked: { recording = true; forceActiveFocus() }
                        onActiveFocusChanged: if (!activeFocus) recording = false
                        Keys.onPressed: event => {
                            if (!recording) return
                            event.accepted = true
                            if (event.key === Qt.Key_Escape) { recording = false; return }
                            if (event.key === Qt.Key_Backspace || event.key === Qt.Key_Delete) { Backend.setHotkey("Off"); recording = false; return }
                            const mods = []
                            if (event.modifiers & Qt.MetaModifier) mods.push("Win")
                            if (event.modifiers & Qt.ControlModifier) mods.push("Ctrl")
                            if (event.modifiers & Qt.AltModifier) mods.push("Alt")
                            if (event.modifiers & Qt.ShiftModifier) mods.push("Shift")
                            let key = ""
                            if ((event.key >= Qt.Key_A && event.key <= Qt.Key_Z) || (event.key >= Qt.Key_0 && event.key <= Qt.Key_9)) key = String.fromCharCode(event.key)
                            else if (event.key >= Qt.Key_F1 && event.key <= Qt.Key_F12) key = "F" + (event.key - Qt.Key_F1 + 1)
                            else if (event.key === Qt.Key_Space) key = "Space"
                            if (key !== "" && mods.length > 0) { Backend.setHotkey(mods.concat([key]).join("+")); recording = false }
                        }
                    }
                }
                Card {
                    glyph: "sparkle"
                    title: "Animations"
                    note: Backend.motion === "on" ? "The gallery pours out of the tray icon and its pictures glide. \"Follow Windows\" uses Windows' Animation effects switch instead."
                          : Backend.motion === "off" ? "Everything appears at once."
                          : Backend.windowsAnimations ? "Follows Windows, where animation effects are on."
                          : "Follows Windows, where animation effects are off, so the gallery appears at once."
                    ComboBox {
                        width: 190
                        textRole: "text"
                        valueRole: "value"
                        model: [{ text: "On", value: "on" }, { text: "Follow Windows", value: "windows" }, { text: "Off", value: "off" }]
                        currentIndex: Math.max(0, indexOfValue(Backend.motion))
                        onActivated: Backend.setMotion(currentValue)
                    }
                }

                // ---- start-up and updates
                Heading { text: Backend.store ? "Taskbar and start-up" : "Start-up and updates" }
                Card {
                    visible: Backend.store
                    glyph: "pin"
                    title: "On the taskbar"
                    note: Backend.pinned ? "Click Summit there for the gallery, scroll on it to change the wallpaper, right-click it for more."
                          : Backend.canPin ? "Keeps Summit in sight: click it for the gallery, scroll on it to change the wallpaper. Windows asks you to confirm."
                          : "Right-click Summit Wallpapers in Start and choose Pin to taskbar."
                    Button {
                        visible: Backend.canPin && !Backend.pinned
                        enabled: !Backend.askingToPin
                        text: Backend.askingToPin ? "Windows asks you…" : "Pin"
                        onClicked: Backend.pin()
                    }
                }
                Card {
                    glyph: "power"
                    title: "Start with Windows"
                    note: "The tray icon is there when you sign in. It uses no processor time while you are not using it."
                    Switch { checked: Backend.startAtLogin; onToggled: Backend.setStartAtLogin(checked) }
                }
                Card {
                    visible: !Backend.store
                    glyph: "arrow-sync"
                    title: "Install updates automatically"
                    note: Backend.installed ? "New versions download in the background and install the next time Summit starts."
                                            : "Running from source: update with git pull instead."
                    Switch { enabled: Backend.installed; checked: Backend.autoUpdate; onToggled: Backend.setAutoUpdate(checked) }
                }

                // ---- the library
                Heading { text: "Library" }
                Card {
                    glyph: "folder-open"
                    title: "Wallpapers folder"
                    note: Backend.libraryFolder + "\nAny picture you put here shows up in the gallery."
                    Button { text: "Open folder"; onClicked: Backend.openLibraryFolder() }
                }

                // ---- about
                Heading { text: "About" }
                Card {
                    glyph: "star"
                    title: "Summit is free and open source"
                    note: "The wallpaper gallery from Summit, a glass desktop for KDE Plasma, by Muhammad Muneeb. A star on GitHub helps other people find it."
                    Button { text: "Star on GitHub"; highlighted: true; onClicked: Backend.openUrl(Backend.homepage) }
                }
                Card {
                    glyph: "bug"
                    title: "Something not right?"
                    note: "Tell us on GitHub. The log is in %LOCALAPPDATA%\\Summit\\Logs."
                    Button { text: "Report a problem"; onClicked: Backend.openUrl(Backend.homepage + "/issues/new") }
                }
                Card {
                    glyph: "info"
                    title: "Credits"
                    note: "Glass after Liquid Glass by Jack Faith (GPL-3.0). Icons: Fluent UI System Icons by Microsoft (MIT). "
                        + "Discover searches Wallhaven and, with your key, Alpha Coders, safe-for-work pictures only; each belongs to its author. Licence: GPL-3.0."
                }
            }
        }
    }
}
