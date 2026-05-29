import sys
import shutil
import platform

from PyQt6.QtWidgets import QApplication, QMessageBox

from config import APP_NAME, APP_VERSION
from core.db import Database
from core.extractor import get_ffmpeg_path
from core.temp_manager import ensure_dirs, purge_stale_temp_files
from ui.main_window import MainWindow


def _check_ffmpeg() -> bool:
    """Return True if ffmpeg is reachable — bundled binary or system PATH."""
    from pathlib import Path
    path = get_ffmpeg_path()
    if path != "ffmpeg":
        return Path(path).exists()
    return shutil.which("ffmpeg") is not None


def _show_ffmpeg_missing() -> None:
    os_name = platform.system()

    if os_name == "Windows":
        detail = (
            "Install ffmpeg with winget:\n"
            "    winget install ffmpeg\n\n"
            "Or download from https://ffmpeg.org/download.html\n"
            "and add the bin\\ folder to your system PATH.\n\n"
            "Restart Shahn Bendz YouTube Sampler after installing."
        )
    elif os_name == "Darwin":
        detail = (
            "Install ffmpeg with Homebrew:\n"
            "    brew install ffmpeg\n\n"
            "Restart Shahn Bendz YouTube Sampler after installing."
        )
    else:
        detail = (
            "Install ffmpeg with your package manager:\n"
            "    sudo apt install ffmpeg      # Debian / Ubuntu\n"
            "    sudo dnf install ffmpeg      # Fedora\n\n"
            "Restart Shahn Bendz YouTube Sampler after installing."
        )

    box = QMessageBox()
    box.setWindowTitle("ffmpeg Required")
    box.setIcon(QMessageBox.Icon.Critical)
    box.setText("ffmpeg was not found on your system PATH.")
    box.setInformativeText(detail)
    box.setStandardButtons(QMessageBox.StandardButton.Ok)
    box.exec()


def _build_stylesheet() -> str:
    return """
        * {
            font-family: "JetBrains Mono", "Space Mono", "Courier New", monospace;
        }
        QWidget {
            background-color: #0D0D0D;
            color: #F0F0F0;
            font-size: 13px;
        }
        QLineEdit {
            background-color: #1A1A1A;
            border: 1px solid #2A2A2A;
            border-radius: 4px;
            padding: 8px 12px;
            color: #F0F0F0;
        }
        QLineEdit:focus {
            border-color: #E8FF00;
        }
        QLineEdit:disabled {
            color: #666666;
        }
        QPushButton {
            background-color: #1A1A1A;
            border: 1px solid #2A2A2A;
            border-radius: 4px;
            padding: 8px 16px;
            color: #F0F0F0;
        }
        QPushButton:hover {
            border-color: #E8FF00;
            color: #E8FF00;
        }
        QPushButton:pressed {
            background-color: #2A2A2A;
        }
        QPushButton:disabled {
            color: #666666;
            border-color: #1A1A1A;
        }
        QScrollBar:vertical {
            background: #0D0D0D;
            width: 8px;
            margin: 0;
        }
        QScrollBar::handle:vertical {
            background: #2A2A2A;
            border-radius: 4px;
            min-height: 24px;
        }
        QScrollBar::handle:vertical:hover {
            background: #444444;
        }
        QScrollBar::add-line:vertical,
        QScrollBar::sub-line:vertical {
            height: 0;
        }
        QScrollBar:horizontal {
            background: #0D0D0D;
            height: 8px;
            margin: 0;
        }
        QScrollBar::handle:horizontal {
            background: #2A2A2A;
            border-radius: 4px;
            min-width: 24px;
        }
        QScrollBar::handle:horizontal:hover {
            background: #444444;
        }
        QScrollBar::add-line:horizontal,
        QScrollBar::sub-line:horizontal {
            width: 0;
        }
        QLabel {
            color: #F0F0F0;
            background: transparent;
        }
        QComboBox {
            background-color: #1A1A1A;
            border: 1px solid #2A2A2A;
            border-radius: 4px;
            padding: 6px 10px;
            color: #F0F0F0;
        }
        QComboBox:hover {
            border-color: #E8FF00;
        }
        QComboBox::drop-down {
            border: none;
            padding-right: 8px;
        }
        QComboBox QAbstractItemView {
            background-color: #1A1A1A;
            border: 1px solid #2A2A2A;
            selection-background-color: #2A2A2A;
            color: #F0F0F0;
        }
        QSpinBox {
            background-color: #1A1A1A;
            border: 1px solid #2A2A2A;
            border-radius: 4px;
            padding: 6px 10px;
            color: #F0F0F0;
        }
        QSpinBox:focus {
            border-color: #E8FF00;
        }
        QDialog {
            background-color: #0D0D0D;
        }
        QMessageBox {
            background-color: #0D0D0D;
        }
        QToolTip {
            background-color: #1A1A1A;
            color: #F0F0F0;
            border: 1px solid #2A2A2A;
            padding: 4px 6px;
        }
        QMenu {
            background-color: #1A1A1A;
            border: 1px solid #2A2A2A;
            color: #F0F0F0;
        }
        QMenu::item:selected {
            background-color: #2A2A2A;
        }
    """


def main() -> None:
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setStyleSheet(_build_stylesheet())

    if not _check_ffmpeg():
        _show_ffmpeg_missing()
        sys.exit(1)

    ensure_dirs()
    purged = purge_stale_temp_files()
    if purged:
        print(f"[startup] purged {purged} stale temp file(s)")

    db = Database()  # calls init_db() internally

    window = MainWindow(db=db)
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
