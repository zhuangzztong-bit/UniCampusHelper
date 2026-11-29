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
    color: "#f5f7fb"

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 32
        spacing: 16

        Label {
            text: "选择学习平台"
            font.pixelSize: 27
            font.weight: Font.DemiBold
            color: "#17233b"
        }
        Label {
            text: "选择后会自动打开对应网站，并在登录完成后继续处理。"
            font.pixelSize: 13
            color: "#65748d"
            wrapMode: Text.Wrap
            Layout.fillWidth: true
        }

        Button {
            id: unipusButton
            objectName: "chooseUnipus"
            Layout.fillWidth: true
            Layout.preferredHeight: 94
            onClicked: chooser.platformChooser.choose("ucampus")
            background: Rectangle {
                radius: 12
                color: unipusButton.hovered ? "#e8efff" : "white"
                border.color: unipusButton.activeFocus ? "#4f74da" : "#dce4ef"
            }
            contentItem: ColumnLayout {
                anchors.left: parent.left
                anchors.leftMargin: 20
                spacing: 5
                Label { text: "U校园"; font.pixelSize: 19; font.weight: Font.DemiBold; color: "#17233b" }
                Label { text: "打开课程平台，登录后扫描与处理课程任务"; font.pixelSize: 12; color: "#65748d" }
            }
        }

        Button {
            id: ptaButton
            objectName: "choosePta"
            Layout.fillWidth: true
            Layout.preferredHeight: 94
            onClicked: chooser.platformChooser.choose("pta")
            background: Rectangle {
                radius: 12
                color: ptaButton.hovered ? "#e8efff" : "white"
                border.color: ptaButton.activeFocus ? "#4f74da" : "#dce4ef"
            }
            contentItem: ColumnLayout {
                anchors.left: parent.left
                anchors.leftMargin: 20
                spacing: 5
                Label { text: "PTA"; font.pixelSize: 19; font.weight: Font.DemiBold; color: "#17233b" }
                Label { text: "自动登录 PTA，随后识别编程题考试"; font.pixelSize: 12; color: "#65748d" }
            }
        }

        Item { Layout.fillHeight: true }
        Label {
            text: "账号有多个考试时，请在打开的网站中进入要处理的考试。"
            font.pixelSize: 11
            color: "#7b879b"
            Layout.fillWidth: true
            wrapMode: Text.Wrap
        }
    }
}
