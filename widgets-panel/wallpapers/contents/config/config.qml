import QtQuick
import org.kde.plasma.plasmoid
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.configuration

ConfigModel {
    ConfigCategory { name: "Gallery"; icon: "view-preview"; source: "config/ConfigGallery.qml" }
    ConfigCategory { name: "Discover"; icon: "globe"; source: "config/ConfigDiscover.qml" }
    // the glass of the desktop card; a panel icon has none
    ConfigCategory { name: "Appearance"; icon: "preferences-desktop-theme"; source: "config/ConfigAppearance.qml"
                     visible: Plasmoid.formFactor === PlasmaCore.Types.Planar }
    ConfigCategory { name: "General"; icon: "preferences-desktop-wallpaper"; source: "config/ConfigGeneral.qml" }
    ConfigCategory { name: "Credits"; icon: "help-about"; source: "config/ConfigCredits.qml" }
}
