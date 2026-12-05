import QtQuick
import QtQuick.Layouts

// Signature element: compact single-strip Course Progress Rail replacing 4 heavy KPI cards.
Rectangle {
    id: overview
    property var counts: ({ all: 0, done: 0, pending: 0 })
    readonly property real completion: counts.all > 0 ? counts.done / counts.all : 0
    property bool compact: false

    implicitHeight: compact ? 46 : 52
    radius: 10
    color: Theme.surface
    border.width: 1
    border.color: Theme.line

    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: overview.compact ? 14 : 18
        anchors.rightMargin: overview.compact ? 14 : 18
        spacing: overview.compact ? 14 : 20

        // Compact inline metrics with tabular numerals
        RowLayout {
            spacing: overview.compact ? 14 : 20

            Repeater {
                model: [
                    { key: "all", title: "总任务", tone: Theme.ink, dot: Theme.muted },
                    { key: "done", title: "已完成", tone: Theme.success, dot: Theme.success },
                    { key: "pending", title: "待完成", tone: Theme.compulsory, dot: Theme.warning }
                ]
                delegate: RowLayout {
                    id: metricItem
                    required property var modelData
                    spacing: 6

                    Rectangle {
                        width: 6; height: 6; radius: 3
                        color: metricItem.modelData.dot
                    }
                    UiText {
                        text: metricItem.modelData.title
                        color: Theme.muted
                        font.pixelSize: 12
                    }
                    UiText {
                        objectName: "overview_" + metricItem.modelData.key
                        text: String(overview.counts[metricItem.modelData.key] || 0)
                        mono: true
                        color: metricItem.modelData.tone
                        font.pixelSize: overview.compact ? 15 : 16
                        font.weight: Font.DemiBold
                        font.features: { "tnum": 1 }
                    }
                }
            }
        }

        Rectangle {
            width: 1; height: 18
            color: Theme.subtleLine
        }

        // Integrated Course Progress Track
        RowLayout {
            Layout.fillWidth: true
            spacing: 12

            UiText {
                visible: !overview.compact
                text: "整体进度"
                color: Theme.muted
                font.pixelSize: 12
            }

            ProgressTrack {
                objectName: "courseProgress"
                Layout.fillWidth: true
                Layout.minimumWidth: 96
                value: overview.completion
                implicitHeight: 7
            }

            UiText {
                objectName: "overview_progress"
                text: (overview.completion * 100).toFixed(1) + "%"
                mono: true
                font.pixelSize: overview.compact ? 14 : 15
                font.weight: Font.DemiBold
                font.features: { "tnum": 1 }
                color: overview.completion >= 0.999 ? Theme.success : Theme.ink
                Layout.preferredWidth: 54
                horizontalAlignment: Text.AlignRight
            }
        }
    }
}
