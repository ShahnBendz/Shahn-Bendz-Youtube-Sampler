from typing import Optional, TYPE_CHECKING

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QCompleter, QComboBox, QDialog, QHBoxLayout, QLabel,
    QLineEdit, QPushButton, QVBoxLayout,
)

from config import COLOR_ACCENT, COLOR_BORDER, MUSICAL_KEYS

if TYPE_CHECKING:
    from core.db import Database
    from core.models import SearchResult

_KEYS = ["None"] + MUSICAL_KEYS


class SaveDialog(QDialog):
    """
    Modal dialog for tagging a sample before saving to the library.
    Tag is required; Key and BPM are optional.
    """

    def __init__(
        self,
        result: 'SearchResult',
        db: 'Database',
        parent=None,
        prefill: Optional[dict] = None,
    ) -> None:
        super().__init__(parent)
        self._result = result
        self._db = db
        self._bpm_valid = True

        self.setWindowTitle("SAVE SAMPLE")
        self.setModal(True)
        self.setMinimumWidth(420)
        self.setStyleSheet("""
            QDialog { background-color: #0D0D0D; }
            QLabel  { color: #F0F0F0; background: transparent; }
        """)

        self._build_ui(prefill or {})
        self._connect_signals()
        self._update_save_enabled()

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------

    def _build_ui(self, prefill: dict) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 24, 24, 24)
        root.setSpacing(14)

        # Title
        title = QLabel("SAVE SAMPLE")
        title.setStyleSheet(
            f"font-size: 14px; font-weight: bold; color: {COLOR_ACCENT}; letter-spacing: 2px;"
        )
        root.addWidget(title)

        # Source info (read-only context)
        info = QLabel(f"{self._result.title}  ·  at {_fmt_ts(self._result.timestamp)}")
        info.setStyleSheet("font-size: 11px; color: #666666;")
        info.setWordWrap(True)
        root.addWidget(info)

        # Tag
        root.addWidget(_field_label("Tag *"))
        self._tag_input = QLineEdit()
        self._tag_input.setPlaceholderText("tag (e.g. vocal, chop, fx)")
        self._tag_input.setText(prefill.get("tag", ""))
        self._setup_tag_autocomplete()
        root.addWidget(self._tag_input)

        # Key
        root.addWidget(_field_label("Key"))
        self._key_combo = QComboBox()
        for k in _KEYS:
            self._key_combo.addItem(k)
        saved_key = prefill.get("key") or "None"
        idx = self._key_combo.findText(saved_key)
        if idx >= 0:
            self._key_combo.setCurrentIndex(idx)
        root.addWidget(self._key_combo)

        # BPM
        root.addWidget(_field_label("BPM (optional)"))
        self._bpm_input = QLineEdit()
        self._bpm_input.setPlaceholderText("bpm (optional)")
        if prefill.get("bpm") is not None:
            self._bpm_input.setText(str(prefill["bpm"]))
        root.addWidget(self._bpm_input)

        self._bpm_error = QLabel("BPM must be a whole number")
        self._bpm_error.setStyleSheet("font-size: 10px; color: #FF4444;")
        self._bpm_error.setVisible(False)
        root.addWidget(self._bpm_error)

        # Buttons
        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        btn_row.addStretch()

        self._cancel_btn = QPushButton("CANCEL")
        self._cancel_btn.setMinimumWidth(90)

        self._save_btn = QPushButton("SAVE")
        self._save_btn.setMinimumWidth(90)
        self._save_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {COLOR_ACCENT};
                color: #0D0D0D;
                font-weight: bold;
                border: none;
                border-radius: 4px;
                padding: 8px 16px;
            }}
            QPushButton:hover {{
                background-color: #FFFFFF;
            }}
            QPushButton:disabled {{
                background-color: #333333;
                color: #666666;
            }}
        """)

        btn_row.addWidget(self._cancel_btn)
        btn_row.addWidget(self._save_btn)
        root.addLayout(btn_row)

    def _setup_tag_autocomplete(self) -> None:
        tags = self._db.get_all_tags()
        completer = QCompleter(tags, self)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        self._tag_input.setCompleter(completer)

    # ------------------------------------------------------------------
    # Signals
    # ------------------------------------------------------------------

    def _connect_signals(self) -> None:
        self._cancel_btn.clicked.connect(self.reject)
        self._save_btn.clicked.connect(self._on_save)
        self._tag_input.textChanged.connect(self._update_save_enabled)
        self._bpm_input.textChanged.connect(self._on_bpm_changed)

    def _on_save(self) -> None:
        if self._save_btn.isEnabled():
            self.accept()

    def _on_bpm_changed(self, text: str) -> None:
        stripped = text.strip()
        if stripped and not stripped.isdigit():
            self._bpm_valid = False
            self._bpm_input.setStyleSheet(
                "QLineEdit { border: 1px solid #FF4444; border-radius: 4px; "
                "background-color: #1A1A1A; padding: 8px 12px; color: #F0F0F0; }"
            )
            self._bpm_error.setVisible(True)
        else:
            self._bpm_valid = True
            self._bpm_input.setStyleSheet("")  # restore global style
            self._bpm_error.setVisible(False)
        self._update_save_enabled()

    def _update_save_enabled(self) -> None:
        tag_ok = bool(self._tag_input.text().strip())
        self._save_btn.setEnabled(tag_ok and self._bpm_valid)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def get_values(self) -> dict:
        key = self._key_combo.currentText()
        bpm_text = self._bpm_input.text().strip()
        return {
            "tag": self._tag_input.text().strip(),
            "key": None if key == "None" else key,
            "bpm": int(bpm_text) if bpm_text else None,
        }


# ------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------

def _field_label(text: str) -> QLabel:
    lbl = QLabel(text)
    lbl.setStyleSheet("font-size: 11px; color: #666666;")
    return lbl


def _fmt_ts(seconds: float) -> str:
    total = int(seconds)
    return f"{total // 60}:{total % 60:02d}"
