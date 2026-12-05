import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ApplicationWindow {
    id: chooser
    required property var platformChooser
    objectName: "platformChooserWindow"
    width: 560
    height: 390
    minimumWidth: 500
    minimumHeight: 350
    visible: true
    title: "UniCampusHelper · 选择学习平台"
    color: Theme.canvas

    Binding {
        target: Theme
        property: "dark"
        value: typeof uiThemeState !== "undefined" && uiThemeState ? uiThemeState.dark : false
        when: typeof uiThemeState !== "undefined" && uiThemeState !== null
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 32
        spacing: 16

        UiText {
            text: "选择学习平台"
            font.pixelSize: 26
            font.weight: Font.DemiBold
            color: Theme.ink
        }
        UiText {
            text: "选择后会自动打开对应网站，并在登录完成后继续处理。"
            font.pixelSize: 13
            color: Theme.muted
            wrapMode: Text.Wrap
            Layout.fillWidth: true
        }

        Button {
            id: unipusButton
            objectName: "chooseUnipus"
            Layout.fillWidth: true
            Layout.preferredHeight: 92
            hoverEnabled: true
            HoverHandler { cursorShape: Qt.PointingHandCursor }
            onClicked: chooser.platformChooser.choose("ucampus")
            background: Rectangle {
                radius: 12
                color: unipusButton.hovered ? Theme.selection : Theme.surface
                border.width: 1
                border.color: unipusButton.activeFocus ? Theme.accent : unipusButton.hovered ? Theme.selectionLine : Theme.line
                Behavior on color { ColorAnimation { duration: Theme.durFast } }
            }
            contentItem: ColumnLayout {
                anchors.left: parent.left
                anchors.leftMargin: 20
                anchors.verticalCenter: parent.verticalCenter
                spacing: 5
                UiText { text: "U校园"; font.pixelSize: 18; font.weight: Font.DemiBold; color: Theme.ink }
                UiText { text: "打开课程平台，登录后扫描与处理课程任务"; font.pixelSize: 12; color: Theme.muted }
            }
        }

        Button {
            id: ptaButton
            objectName: "choosePta"
            Layout.fillWidth: true
            Layout.preferredHeight: 92
            hoverEnabled: true
            HoverHandler { cursorShape: Qt.PointingHandCursor }
            onClicked: chooser.platformChooser.choose("pta")
            background: Rectangle {
                radius: 12
                color: ptaButton.hovered ? Theme.selection : Theme.surface
                border.width: 1
                border.color: ptaButton.activeFocus ? Theme.accent : ptaButton.hovered ? Theme.selectionLine : Theme.line
                Behavior on color { ColorAnimation { duration: Theme.durFast } }
            }
            contentItem: ColumnLayout {
                anchors.left: parent.left
                anchors.leftMargin: 20
                anchors.verticalCenter: parent.verticalCenter
                spacing: 5
                UiText { text: "PTA"; font.pixelSize: 18; font.weight: Font.DemiBold; color: Theme.ink }
                UiText { text: "自动登录 PTA，随后识别编程题考试"; font.pixelSize: 12; color: Theme.muted }
            }
        }

        Item { Layout.fillHeight: true }
        UiText {
            text: "账号有多个考试时，请在打开的网站中进入要处理的考试。"
            font.pixelSize: 11
            color: Theme.muted
            Layout.fillWidth: true
            wrapMode: Text.Wrap
        }
    }
}
