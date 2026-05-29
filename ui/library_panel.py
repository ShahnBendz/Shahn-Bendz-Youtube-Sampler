from typing import TYPE_CHECKING, Optional

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QComboBox, QFrame, QHBoxLayout, QLabel, QScrollArea,
    QSizePolicy, QSpacerItem, QVBoxLayout, QWidget,
)

from config import (
    COLOR_ACCENT, COLOR_BORDER, COLOR_SURFACE, COLOR_TEXT_SECONDARY,
)
from ui.library_sample_card import LibrarySampleCard

if TYPE_CHECKING:
    from core.db import Database

_ALL = "ALL"
_MUSICAL_KEYS_FILTER = [
    "C Major", "C Minor", "C# Major", "C# Minor",
    "D Major", "D Minor", "D# Major", "D# Minor",
    "E Major", "E Minor",
    "F Major", "F Minor", "F# Major", "F# Minor",
    "G Major", "G Minor", "G# Major", "G# Minor",
    "A Major", "A Minor", "A# Major", "A# Minor",
    "B Major", "B Minor",
    "Unknown",
]


class LibraryPanel(QWidget):
    """
    Sidebar library panel.  Shows saved samples with Tag / Key / BPM filters.
    Any filter change triggers refresh().  refresh() also updates the filter
    option lists so newly saved tags appear immediately.
    """

    def __init__(
        self,
        db: 'Database',
        main_window,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._db = db
        self._main_window = main_window

        self.setFixedWidth(280)
        self.setStyleSheet(f"""
            LibraryPanel {{
                background-color: {COLOR_SURFACE};
                border-left: 1px solid {COLOR_BORDER};
            }}
        """)

        self._build_ui()
        self._connect_signals()
        self.refresh()

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Inner padded container
        inner = QWidget()
        inner.setStyleSheet(f"background-color: {COLOR_SURFACE};")
        layout = QVBoxLayout(inner)
        layout.setContentsMargins(16, 24, 16, 12)
        layout.setSpacing(10)

        # Header
        heading = QLabel("LIBRARY")
        heading.setStyleSheet(f"""
            font-size: 11px;
            letter-spacing: 4px;
            color: {COLOR_ACCENT};
            font-weight: bold;
            background: transparent;
        """)
        layout.addWidget(heading)

        # Filter row
        filter_row = QHBoxLayout()
        filter_row.setSpacing(6)

        self._tag_filter = _filter_combo()
        self._key_filter = _filter_combo()
        self._bpm_filter = _filter_combo()

        filter_row.addWidget(self._tag_filter, stretch=2)
        filter_row.addWidget(self._key_filter, stretch=3)
        filter_row.addWidget(self._bpm_filter, stretch=1)
        layout.addLayout(filter_row)

        # Divider between filter row and sample list
        divider = QFrame()
        divider.setFrameShape(QFrame.Shape.HLine)
        divider.setFixedHeight(1)
        divider.setStyleSheet("background-color: #2A2A2A; border: none;")
        layout.addWidget(divider)

        # Sample scroll area
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )

        self._list_container = QWidget()
        self._list_container.setStyleSheet(f"background-color: {COLOR_SURFACE};")
        self._list_layout = QVBoxLayout(self._list_container)
        self._list_layout.setContentsMargins(0, 0, 4, 0)
        self._list_layout.setSpacing(8)
        self._list_layout.addStretch()

        self._scroll.setWidget(self._list_container)
        layout.addWidget(self._scroll, stretch=1)

        root.addWidget(inner)

    def _connect_signals(self) -> None:
        self._tag_filter.currentTextChanged.connect(lambda _: self.refresh())
        self._key_filter.currentTextChanged.connect(lambda _: self.refresh())
        self._bpm_filter.currentTextChanged.connect(lambda _: self.refresh())

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def refresh(self) -> None:
        """Rebuild the sample list using active filters. Updates filter options."""
        self._rebuild_filter_options()

        tag = _filter_val(self._tag_filter)
        key = _filter_val(self._key_filter)
        bpm_text = _filter_val(self._bpm_filter)
        bpm = int(bpm_text) if bpm_text and bpm_text.isdigit() else None

        samples = self._db.get_samples(tag=tag, key=key, bpm=bpm)

        # Clear existing cards (keep the trailing stretch)
        while self._list_layout.count() > 1:
            item = self._list_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        if not samples:
            empty = QLabel("NO SAVED SAMPLES")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setStyleSheet(
                "color: #444444; font-size: 11px; background: transparent;"
            )
            self._list_layout.insertWidget(0, empty)
        else:
            for i, row in enumerate(samples):
                card = LibrarySampleCard(dict(row), self._db, self._main_window)
                self._list_layout.insertWidget(i, card)

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _rebuild_filter_options(self) -> None:
        """Repopulate Tag and BPM dropdowns without triggering refresh recursion."""
        # --- Tag ---
        current_tag = self._tag_filter.currentText()
        self._tag_filter.blockSignals(True)
        self._tag_filter.clear()
        self._tag_filter.addItem(_ALL)
        for t in self._db.get_all_tags():
            self._tag_filter.addItem(t)
        idx = self._tag_filter.findText(current_tag)
        self._tag_filter.setCurrentIndex(max(0, idx))
        self._tag_filter.blockSignals(False)

        # --- Key (static list, just ensure ALL is present) ---
        if self._key_filter.count() == 0:
            self._key_filter.blockSignals(True)
            self._key_filter.addItem(_ALL)
            for k in _MUSICAL_KEYS_FILTER:
                self._key_filter.addItem(k)
            self._key_filter.blockSignals(False)

        # --- BPM ---
        current_bpm = self._bpm_filter.currentText()
        self._bpm_filter.blockSignals(True)
        self._bpm_filter.clear()
        self._bpm_filter.addItem(_ALL)
        for b in self._db.get_all_bpms():
            self._bpm_filter.addItem(str(b))
        idx = self._bpm_filter.findText(current_bpm)
        self._bpm_filter.setCurrentIndex(max(0, idx))
        self._bpm_filter.blockSignals(False)


# ------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------

def _filter_combo() -> QComboBox:
    cb = QComboBox()
    cb.addItem(_ALL)
    cb.setFixedHeight(26)
    cb.setStyleSheet("""
        QComboBox {
            font-size: 11px;
            padding: 3px 6px;
            border: 1px solid #2A2A2A;
            border-radius: 4px;
        }
        QComboBox:hover {
            border-color: #E8FF00;
        }
    """)
    return cb


def _filter_val(combo: QComboBox) -> Optional[str]:
    """Return None when filter is ALL, otherwise the selected text."""
    text = combo.currentText()
    return None if text == _ALL else text
