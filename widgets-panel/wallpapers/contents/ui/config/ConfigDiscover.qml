/*
    Wallpapers: where Discover looks. Wallhaven needs nothing; Alpha Coders needs a key of your own.
*/
import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.kcmutils as KCM
import "../gallery" as Gallery

KCM.SimpleKCM {
    property alias cfg_alphaCodersKey: key.text
    property string cfg_alphaCodersKeyDefault: ""
    // on the other pages; Plasma hands every page every setting
    property int cfg_galleryStyle
    property int cfg_galleryStyleDefault: 1
    property bool cfg_matchAccent
    property bool cfg_matchAccentDefault: false
    property bool cfg_frostOtherScreens
    property bool cfg_frostOtherScreensDefault: false

    readonly property Gallery.KeyCheck checker: Gallery.KeyCheck { id: check; key: key.text.trim() }

    ColumnLayout {
        spacing: Kirigami.Units.smallSpacing

        SettingsGroup {
            SettingRow {
                title: "Wallhaven"
                hint: "Always on. Nothing to set up."
                Kirigami.UrlButton { url: "https://wallhaven.cc"; text: "wallhaven.cc" }
            }
            Kirigami.Separator { Layout.fillWidth: true }
            SettingRow {
                title: "Alpha Coders"
                hint: "Looks for more once Wallhaven has shown everything. Needs a free key of your own."
                Kirigami.UrlButton { url: check.home; text: "Get a key" }
            }
            RowLayout {
                Layout.fillWidth: true
                spacing: Kirigami.Units.smallSpacing
                Kirigami.PasswordField {
                    id: key
                    Layout.fillWidth: true
                    placeholderText: "Paste your key here"
                    onAccepted: if (test.enabled) check.ask()
                }
                QQC2.Button {
                    id: test
                    text: "Check"
                    enabled: check.key !== "" && !check.busy
                    onClicked: check.ask()
                }
            }
            QQC2.Label {
                Layout.fillWidth: true
                visible: check.answer !== ""
                text: check.answer
                wrapMode: Text.Wrap
                color: check.refused ? Kirigami.Theme.negativeTextColor : Kirigami.Theme.textColor
            }
        }
        Footnote {
            text: "Only pictures that are safe for work: both sites keep the others back, and Discover checks the tags "
                + "as well. 4K comes first, then smaller ones: down to 1440p on a 4K screen, down to your screen's own "
                + "size on a smaller one.\n"
                + "The key stays on this computer and is sent to Alpha Coders alone, together with what you search for. "
                + "A free one allows 500 searches a day."
        }
    }
}
