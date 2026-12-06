"""Global application stylesheet — modern dark gallery theme."""

STYLESHEET = """
/* ── Base ─────────────────────────────────────────────── */
QMainWindow, #centralRoot, QDialog {
    background-color: #0b0d10;
    color: #e6edf3;
    font-family: "Segoe UI Variable", "Segoe UI", "Microsoft YaHei UI", system-ui, sans-serif;
    font-size: 13px;
}

QWidget {
    color: #e6edf3;
    font-family: "Segoe UI Variable", "Segoe UI", "Microsoft YaHei UI", system-ui, sans-serif;
    font-size: 13px;
    selection-background-color: #4f7cff;
    selection-color: #ffffff;
}

QLabel {
    background: transparent;
}

/* ── Scrollbars ───────────────────────────────────────── */
QScrollArea {
    border: none;
    background: transparent;
}

QScrollBar:vertical {
    width: 7px;
    background: transparent;
    margin: 4px 2px 4px 0;
}

QScrollBar:horizontal {
    height: 7px;
    background: transparent;
    margin: 0 4px 2px 4px;
}

QScrollBar::handle:vertical, QScrollBar::handle:horizontal {
    background: #262b36;
    border-radius: 3px;
    min-height: 40px;
    min-width: 40px;
}

QScrollBar::handle:vertical:hover, QScrollBar::handle:horizontal:hover {
    background: #3d4557;
}

QScrollBar::add-line, QScrollBar::sub-line,
QScrollBar::add-page, QScrollBar::sub-page {
    background: none;
    border: none;
    width: 0;
    height: 0;
}

/* ── Sidebar ──────────────────────────────────────────── */
#sidebar {
    background-color: #0f1217;
    border-right: 1px solid #1a1e26;
}

#sidebarScroll, #sidebarScrollContent {
    background-color: transparent;
}

#sidebarBrandMark {
    color: #4f7cff;
    font-size: 15px;
    font-weight: 700;
}

#sidebarBrand {
    color: #f3f4f6;
    font-size: 15px;
    font-weight: 700;
    letter-spacing: -0.2px;
}

#sidebarSection {
    color: #5b6370;
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 1.2px;
    padding: 12px 8px 4px 8px;
}

#sidebarSortBtn {
    background-color: transparent;
    color: #6e7681;
    border: 1px solid transparent;
    border-radius: 6px;
    padding: 2px 7px;
    font-size: 11px;
    font-weight: 500;
}

#sidebarSortBtn:hover {
    background-color: #171b23;
    color: #c9d1d9;
    border-color: #242934;
}

#sidebarItem {
    border-radius: 9px;
    background: transparent;
    border: 1px solid transparent;
}

#sidebarItem:hover {
    background-color: #161a21;
}

#sidebarItem[active="true"] {
    background-color: #1a202c;
    border-color: #273042;
}

#sidebarAccent {
    background-color: transparent;
    border-radius: 1px;
}

#sidebarAccent[active="true"] {
    background-color: #4f7cff;
}

#sidebarIcon {
    color: #8b949e;
    font-size: 13px;
}

#sidebarPoster {
    border-radius: 5px;
    background-color: #171b23;
}

#sidebarTitle {
    color: #dce2ea;
    font-weight: 500;
    font-size: 13px;
}

#sidebarCount {
    color: #6b7280;
    font-size: 11px;
    padding-left: 4px;
}

/* ── Top bar ──────────────────────────────────────────── */
#topBar {
    background-color: #0f1217;
    border-bottom: 1px solid #1a1e26;
}

#viewTitle {
    font-size: 19px;
    font-weight: 600;
    color: #f3f4f6;
    letter-spacing: -0.2px;
}

#viewSubtitle {
    color: #7d8590;
    font-size: 12px;
}

#syncPill {
    background-color: #151b26;
    color: #7da2ff;
    border: 1px solid #243049;
    border-radius: 12px;
    padding: 4px 10px;
    font-size: 11px;
    font-weight: 500;
}

#searchBox {
    background-color: #151921;
    border: 1px solid #232833;
    border-radius: 10px;
    padding: 7px 12px;
    color: #e6edf3;
    min-width: 220px;
    max-width: 300px;
}

#searchBox:focus {
    border-color: #4f7cff;
    background-color: #181d26;
}

#sizeSlider {
    min-width: 84px;
    max-width: 96px;
}

#sizeSlider::groove:horizontal {
    height: 4px;
    background: #222733;
    border-radius: 2px;
}

#sizeSlider::sub-page:horizontal {
    background: #4f7cff;
    border-radius: 2px;
}

#sizeSlider::handle:horizontal {
    background: #e6edf3;
    width: 12px;
    height: 12px;
    margin: -4px 0;
    border-radius: 6px;
}

#ghostButton {
    background-color: transparent;
    color: #9ca3af;
    border: 1px solid #232833;
    border-radius: 9px;
    padding: 6px 12px;
    font-weight: 500;
}

#ghostButton:hover {
    background-color: #171b23;
    color: #f3f4f6;
    border-color: #303746;
}

#menuButton {
    background-color: transparent;
    color: #9ca3af;
    border: 1px solid transparent;
    border-radius: 9px;
    padding: 6px 10px;
    font-size: 17px;
    font-weight: bold;
}

#menuButton::menu-indicator {
    image: none;
    width: 0px;
}

#menuButton:hover {
    background-color: #171b23;
    color: #f3f4f6;
}

#winCtrlBtn, #winCloseBtn {
    background-color: transparent;
    color: #8b949e;
    border: none;
    border-radius: 7px;
    font-size: 13px;
    font-weight: 500;
    min-width: 34px;
    max-width: 34px;
    min-height: 28px;
    max-height: 28px;
}

#winCtrlBtn:hover {
    background-color: #1a1f29;
    color: #ffffff;
}

#winCloseBtn:hover {
    background-color: #d9304f;
    color: #ffffff;
}

QMenu {
    background-color: #151921;
    border: 1px solid #252b36;
    border-radius: 10px;
    padding: 6px;
}

QMenu::item {
    padding: 8px 24px 8px 12px;
    border-radius: 6px;
    color: #e6edf3;
}

QMenu::item:selected {
    background-color: #212838;
}

QMenu::item:disabled {
    color: #5b6370;
}

QMenu::separator {
    height: 1px;
    background: #232833;
    margin: 4px 8px;
}

/* ── Photo Grid & Hero Banner ─────────────────────────── */
#photoGrid {
    background-color: #0b0d10;
}

#heroCover {
    background-color: #151921;
    border-radius: 10px;
}

#heroTitle {
    color: #ffffff;
    font-size: 22px;
    font-weight: 700;
    letter-spacing: -0.3px;
}

#heroMeta {
    color: #b4bcc8;
    font-size: 12px;
}

#heroTag {
    background-color: rgba(255, 255, 255, 0.08);
    color: #d0d7e2;
    border: 1px solid rgba(255, 255, 255, 0.10);
    border-radius: 10px;
    padding: 2px 9px;
    font-size: 11px;
}

#heroDesc {
    color: #9ca5b4;
    font-size: 12px;
    line-height: 1.4;
}

#heroActionBtn {
    background-color: rgba(22, 26, 35, 0.85);
    color: #e6edf3;
    border: 1px solid rgba(255, 255, 255, 0.14);
    border-radius: 9px;
    padding: 7px 14px;
    font-size: 12px;
    font-weight: 500;
    min-width: 116px;
}

#heroActionBtn:hover {
    background-color: rgba(36, 43, 58, 0.95);
    border-color: #4f7cff;
}

#heroActionBtn:disabled {
    color: #525965;
    border-color: rgba(255, 255, 255, 0.05);
}

/* ── Lightbox ─────────────────────────────────────────── */
#lightbox {
    background-color: rgba(6, 8, 11, 0.98);
}

#lightboxImageArea {
    background-color: transparent;
}

#lightboxInfo {
    background-color: #0f1217;
    border-left: 1px solid #1a1e26;
}

#lightboxPoster {
    border-radius: 10px;
    background-color: #171b23;
}

#lightboxGameName {
    font-size: 17px;
    font-weight: 600;
    color: #ffffff;
    letter-spacing: -0.2px;
}

#lightboxMeta {
    color: #7d8590;
    font-size: 12px;
    line-height: 1.45;
}

#lightboxDesc {
    color: #b0b8c4;
    font-size: 13px;
    line-height: 1.55;
}

#lightboxDescScroll {
    border: none;
    background: transparent;
}

#lightboxCounter {
    color: #8b949e;
    font-size: 12px;
}

#lightboxHudBtn {
    background-color: rgba(22, 26, 34, 0.88);
    color: #d0d7e2;
    border: 1px solid #262c38;
    border-radius: 9px;
    padding: 6px 12px;
    font-size: 12px;
    font-weight: 500;
}

#lightboxHudBtn:hover {
    background-color: #212633;
    color: #ffffff;
    border-color: #3a4356;
}

#lightboxHudBtn[active="true"] {
    background-color: rgba(255, 77, 109, 0.16);
    color: #ff6b86;
    border-color: rgba(255, 77, 109, 0.45);
}

#lightboxDangerBtn {
    background-color: rgba(22, 26, 34, 0.88);
    color: #9ca3af;
    border: 1px solid #262c38;
    border-radius: 9px;
    padding: 6px 12px;
    font-size: 12px;
    font-weight: 500;
}

#lightboxDangerBtn:hover {
    background-color: rgba(220, 38, 38, 0.18);
    color: #fca5a5;
    border-color: rgba(220, 38, 38, 0.45);
}

#lightboxNav {
    background-color: rgba(20, 24, 31, 0.85);
    color: #e6edf3;
    border: 1px solid #282e3b;
    border-radius: 22px;
    font-size: 22px;
    font-weight: 300;
}

#lightboxNav:hover {
    background-color: rgba(38, 45, 58, 0.95);
    border-color: #4f7cff;
}

#lightboxNav:disabled {
    background-color: rgba(14, 16, 21, 0.4);
    color: #323743;
    border-color: #191d25;
}

#lightboxClose {
    background-color: rgba(22, 26, 34, 0.88);
    color: #9ca3af;
    border: 1px solid #262c38;
    border-radius: 17px;
    font-size: 13px;
    font-weight: 600;
}

#lightboxClose:hover {
    background-color: #252b38;
    color: #ffffff;
}

#lightboxAction {
    background-color: #171b23;
    color: #d0d7e2;
    border: 1px solid #232833;
    border-radius: 9px;
    padding: 9px 12px;
    font-weight: 500;
}

#lightboxAction:hover {
    background-color: #212733;
    color: #ffffff;
    border-color: #343c4d;
}

/* ── Tooltips & Dialogs ───────────────────────────────── */
QToolTip {
    background-color: #171b23;
    color: #e6edf3;
    border: 1px solid #282e3b;
    border-radius: 6px;
    padding: 6px 10px;
    font-size: 12px;
}

QMessageBox {
    background-color: #11141a;
}

QMessageBox QLabel {
    color: #e6edf3;
}

QMessageBox QPushButton {
    background-color: #1a1f29;
    color: #e6edf3;
    border: 1px solid #282e3b;
    border-radius: 8px;
    padding: 6px 16px;
    min-width: 72px;
}

QMessageBox QPushButton:hover {
    background-color: #252c3a;
}

QPushButton:focus, QLineEdit:focus {
    outline: none;
}
"""
