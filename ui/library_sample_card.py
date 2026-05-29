from pathlib import Path
from typing import TYPE_CHECKING, Optional

from PyQt6.QtCore import QMimeData, QPoint, Qt, QUrl
from PyQt6.QtGui import QColor, QDrag, QFont, QFontMetrics, QPainter, QPixmap
from PyQt6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QMenu, QMessageBox,
    QPushButton, QSizePolicy, QVBoxLayout, QWidget,
)

from config import (
    COLOR_ACCENT, COLOR_BORDER, COLOR_SURFACE,
    COLOR_TEXT_PRIMARY, COLOR_TEXT_SECONDARY,
)

if TYPE_CHECKING:
    from core.db import Database


class LibrarySampleCard(QFrame):
    """
    Displays one saved library sample.
    Broken state is shown when the file is missing from disk — card is still
    rendered but play/drag are disabled and a delete offer is shown.
    """

    _CARD_HEIGHT = 84

    def __init__(
        self,
        sample: dict,
        db: 'Database',
        main_window,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._sample = sample
        self._db = db
        self._main_window = main_window
        self._is_playing = False

        self._file_path = Path(sample['file_path']) if sample.get('file_path') else None
        self._file_ok = bool(self._file_path and self._file_path.exists())

        self.setFixedHeight(self._CARD_HEIGHT)
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self._set_border(False)
        self._build_ui()
        self._connect_signals()

    # ------------------------------------------------------------------
    # Appearance
    # ------------------------------------------------------------------

    def _set_border(self, hovered: bool) -> None:
        if self._is_playing:
            style = f"""
                LibrarySampleCard {{
                    background-color: {COLOR_SURFACE};
                    border-top: 1px solid {COLOR_BORDER};
                    border-right: 1px solid {COLOR_BORDER};
                    border-bottom: 1px solid {COLOR_BORDER};
                    border-left: 3px solid {COLOR_ACCENT};
                    border-radius: 6px;
                }}
            """
        elif hovered:
            style = f"""
                LibrarySampleCard {{
                    background-color: {COLOR_SURFACE};
                    border: 1px solid {COLOR_ACCENT};
                    border-radius: 6px;
                }}
            """
        else:
            style = f"""
                LibrarySampleCard {{
                    background-color: {COLOR_SURFACE};
                    border: 1px solid {COLOR_BORDER};
                    border-radius: 6px;
                }}
            """
        self.setStyleSheet(style)

    def enterEvent(self, event) -> None:  # noqa: N802
        self._set_border(True)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._set_border(False)
        super().leaveEvent(event)

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 10, 12, 10)
        root.setSpacing(6)

        # --- top row: tag badge + filename ---
        top_row = QHBoxLayout()
        top_row.setSpacing(8)

        if self._sample.get('tag'):
            badge = QLabel(self._sample['tag'])
            badge.setStyleSheet(f"""
                color: #0D0D0D;
                background-color: {COLOR_ACCENT};
                font-size: 9px;
                font-weight: bold;
                padding: 1px 6px;
                border-radius: 3px;
            """)
            badge.setFixedHeight(18)
            top_row.addWidget(badge)

        filename = self._sample.get('filename', 'unknown.wav')
        self._filename_label = _ElidedLabel(filename)
        self._filename_label.setStyleSheet(
            f"font-size: 11px; font-weight: bold; color: "
            f"{'#FF6666' if not self._file_ok else COLOR_TEXT_PRIMARY}; background: transparent;"
        )
        top_row.addWidget(self._filename_label, stretch=1)
        root.addLayout(top_row)

        # --- bottom row: metadata + buttons ---
        bot_row = QHBoxLayout()
        bot_row.setSpacing(8)

        # metadata chips
        meta_parts = []
        if self._sample.get('key'):
            meta_parts.append(self._sample['key'])
        if self._sample.get('bpm'):
            meta_parts.append(f"{self._sample['bpm']} bpm")
        if not self._file_ok:
            meta_parts.insert(0, "FILE MISSING")

        if meta_parts:
            meta = QLabel("  ·  ".join(meta_parts))
            meta.setStyleSheet(
                f"font-size: 10px; color: "
                f"{'#FF6666' if not self._file_ok else COLOR_TEXT_SECONDARY}; background: transparent;"
            )
            bot_row.addWidget(meta)

        bot_row.addStretch()

        # PLAY button
        self._play_btn = QPushButton("PLAY")
        self._play_btn.setFixedHeight(24)
        self._play_btn.setMinimumWidth(46)
        self._play_btn.setStyleSheet(
            "font-size: 9px; letter-spacing: 1px; padding: 2px 6px;"
        )
        self._play_btn.setEnabled(self._file_ok)
        bot_row.addWidget(self._play_btn)

        # Drag handle
        self._drag_label = QLabel("drag")
        self._drag_label.setFixedHeight(24)
        self._drag_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._drag_label.setStyleSheet(f"""
            color: {COLOR_TEXT_SECONDARY if self._file_ok else '#333333'};
            font-size: 10px;
            padding: 2px 8px;
            border: 1px solid {COLOR_BORDER if self._file_ok else '#1E1E1E'};
            border-radius: 4px;
            background: transparent;
        """)
        if self._file_ok:
            self._drag_label.setCursor(Qt.CursorShape.OpenHandCursor)
        bot_row.addWidget(self._drag_label)

        root.addLayout(bot_row)

    def _connect_signals(self) -> None:
        self._play_btn.clicked.connect(self._on_play_clicked)

    # ------------------------------------------------------------------
    # Playback
    # ------------------------------------------------------------------

    def set_playing(self, is_playing: bool) -> None:
        self._is_playing = is_playing
        self._play_btn.setText("PAUSE" if is_playing else "PLAY")
        self._set_border(False)

    def _on_play_clicked(self) -> None:
        if not self._file_ok or self._file_path is None:
            return
        if not self._file_path.exists():
            print(f'[library] WAV missing at play time: {self._file_path}')
            self._main_window.stop_playback()
            return
        if self._is_playing:
            self._main_window.stop_playback()
        else:
            self._main_window.play_from_path(self._file_path, self)

    # ------------------------------------------------------------------
    # Drag to DAW
    # ------------------------------------------------------------------

    def mousePressEvent(self, event) -> None:  # noqa: N802
        # Only initiate drag when clicking the drag label area
        child = self.childAt(event.pos())
        if child is not self._drag_label:
            super().mousePressEvent(event)
            return

        if event.button() != Qt.MouseButton.LeftButton:
            super().mousePressEvent(event)
            return

        if not self._file_ok or not self._file_path or not self._file_path.exists():
            print(f'[drag] library WAV missing: {self._file_path}')
            super().mousePressEvent(event)
            return

        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(str(self._file_path))])

        pixmap = QPixmap(200, 40)
        pixmap.fill(QColor('#1A1A1A'))
        painter = QPainter(pixmap)
        painter.setPen(QColor('#E8FF00'))
        painter.setFont(QFont('monospace', 9))
        painter.drawText(
            pixmap.rect(), Qt.AlignmentFlag.AlignCenter, self._file_path.name
        )
        painter.end()

        drag = QDrag(self)
        drag.setMimeData(mime)
        drag.setPixmap(pixmap)
        drag.setHotSpot(QPoint(100, 20))
        drag.exec(Qt.DropAction.CopyAction)

    # ------------------------------------------------------------------
    # Context menu
    # ------------------------------------------------------------------

    def contextMenuEvent(self, event) -> None:  # noqa: N802
        menu = QMenu(self)
        menu.addAction("Edit Tags", self._edit_tags)
        menu.addAction("Delete", self._confirm_delete)
        menu.exec(event.globalPos())

    def _edit_tags(self) -> None:
        from ui.save_dialog import SaveDialog

        # Build a minimal stub result for SaveDialog context line
        class _Stub:
            title = self._sample.get('source_title') or self._sample.get('filename', '')
            timestamp = self._sample.get('timestamp_in_source', 0.0)

        prefill = {
            'tag': self._sample.get('tag') or '',
            'key': self._sample.get('key'),
            'bpm': self._sample.get('bpm'),
        }
        dialog = SaveDialog(_Stub(), self._db, parent=self._main_window, prefill=prefill)
        if dialog.exec():
            values = dialog.get_values()
            self._db.update_sample_metadata(
                self._sample['id'],
                values['tag'],
                values['key'],
                values['bpm'],
            )
            self._main_window.library_panel.refresh()

    def _confirm_delete(self) -> None:
        filename = self._sample.get('filename', 'this sample')
        reply = QMessageBox.question(
            self,
            "Delete Sample",
            f"Permanently delete {filename}?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        # Delete file from disk — failure is non-fatal
        if self._file_path and self._file_path.exists():
            try:
                self._file_path.unlink()
            except OSError as exc:
                print(f'[library] could not delete file: {exc}')

        # Always remove db record regardless of file deletion outcome
        self._db.delete_sample(self._sample['id'])
        self._main_window.library_panel.refresh()


# ------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------

class _ElidedLabel(QLabel):
    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        fm = QFontMetrics(self.font())
        elided = fm.elidedText(
            self.text(), Qt.TextElideMode.ElideRight, self.width()
        )
        p.setPen(self.palette().color(self.foregroundRole()))
        p.drawText(self.rect(), int(self.alignment()), elided)
