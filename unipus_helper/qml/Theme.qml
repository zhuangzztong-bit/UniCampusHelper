pragma Singleton
import QtQuick

QtObject {
    // Adaptive Paper & Slate Semantic Palette (Apple HIG Light & Dark, verified via scripts/contrast.mjs >= 4.5:1)
    // Automatically follows OS light/dark appearance via uiThemeState / Qt.styleHints.colorScheme
    property bool dark: Qt.styleHints.colorScheme === Qt.ColorScheme.Dark
    readonly property string fontFamily: Qt.application.font.family
    property string monoFamily: Qt.platform.os === "windows" ? "Consolas" : "Menlo"

    // 4-step surface hierarchy (Light: warm cloud paper | Dark: elevated slate planes)
    readonly property color canvas: dark ? "#11161f" : "#f5f7fb"
    readonly property color sidebar: dark ? "#161c27" : "#edf1f7"
    readonly property color surface: dark ? "#1b2230" : "#ffffff"
    readonly property color raised: dark ? "#222b3c" : "#f1f5fa"
    readonly property color hover: dark ? "#2a3548" : "#e6edf6"

    // Crisp 1px hairlines
    readonly property color line: dark ? "#313e54" : "#d6dfec"
    readonly property color subtleLine: dark ? "#263143" : "#e5ebf4"

    // Ink hierarchy (Light: 5.31:1–16.03:1 | Dark: 5.54:1–16.14:1, zero pure #000000/#ffffff)
    readonly property color ink: dark ? "#eef2f8" : "#182230"
    readonly property color secondary: dark ? "#b6c2d4" : "#475569"
    readonly property color muted: dark ? "#94a3b8" : "#55647a"

    // Primary interaction academic cobalt blue (white on accentFill: 5.17:1)
    readonly property color accent: dark ? "#60a5fa" : "#2563eb"
    readonly property color accentBright: dark ? "#93c5fd" : "#1d4ed8"
    readonly property color accentFill: "#2563eb"
    readonly property color accentHover: dark ? "#3b82f6" : "#1d4ed8"
    readonly property color accentPressed: dark ? "#1d4ed8" : "#1e40af"
    readonly property color navigation: dark ? "#1e3152" : "#e0ebff"
    readonly property color selection: dark ? "#1a2942" : "#edf4ff"
    readonly property color selectionHover: dark ? "#223656" : "#e1ecff"
    readonly property color selectionLine: dark ? "#3b5d94" : "#bcd3fe"
    readonly property color track: dark ? "#2a3548" : "#dde5f0"

    // Semantic: Success / Calm Pine Green
    readonly property color success: dark ? "#4ade80" : "#15803d"
    readonly property color successInk: dark ? "#86efac" : "#166534"
    readonly property color successSurface: dark ? "#142c21" : "#ecfdf3"
    readonly property color successLine: dark ? "#1f5138" : "#bbf7d0"

    // Semantic: Warning & Compulsory / Warm Amber
    readonly property color warning: dark ? "#fbbf24" : "#b45309"
    readonly property color warningSurface: dark ? "#2d2312" : "#fffbeb"
    readonly property color warningLine: dark ? "#5c4318" : "#fde68a"
    readonly property color compulsory: dark ? "#fbbf24" : "#b45309"
    readonly property color compulsorySurface: dark ? "#302412" : "#fef3c7"
    readonly property color compulsoryLine: dark ? "#6b4c1a" : "#fcd34d"
    readonly property color requiredInk: dark ? "#fde68a" : "#92400e"

    // Semantic: Error & Recording Crimson (Light error on errorSurface: 5.24:1 | Dark: 5.89:1)
    readonly property color error: dark ? "#f87171" : "#c81e1e"
    readonly property color errorSurface: dark ? "#33181c" : "#fef2f2"
    readonly property color errorHover: dark ? "#452025" : "#fee2e2"
    readonly property color errorPressed: dark ? "#57272d" : "#fecaca"
    readonly property color errorLine: dark ? "#7f2f38" : "#fecaca"
    readonly property color recordRed: dark ? "#f87171" : "#c81e1e"
    readonly property color recordSurface: dark ? "#33181c" : "#fef2f2"

    // Motion tokens (crisp OutCubic, exit = 0.7x enter)
    readonly property int durInstant: 90
    readonly property int durFast: 160
    readonly property int durBase: 220
    readonly property int durExit: 150
    readonly property int durProgress: 320
}
