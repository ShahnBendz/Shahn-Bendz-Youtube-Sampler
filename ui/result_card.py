import array as _array
from pathlib import Path
from typing import TYPE_CHECKING, Optional

from PyQt6.QtCore import QMimeData, QPoint, QRect, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import (
    QColor, QDrag, QFont, QFontMetrics, QPainter, QPen, QPixmap,
)
from PyQt6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout,
    QWidget,
)

from config import (
    COLOR_ACCENT, COLOR_BORDER, COLOR_SURFACE,
    COLOR_TEXT_PRIMARY, COLOR_TEXT_SECONDARY,
)
from core.models import ExtractionState, SearchResult

if TYPE_CHECKING:
    from ui.main_window import MainWindow


class ResultCard(QFrame):
    """
    Displays one search result across four states:
      PENDING     — waveform area shows 'EXTRACTING…', play/drag disabled
      EXTRACTING  — same
      READY       — waveform bars rendered, play/drag enabled
      FAILED      — waveform area shows 'UNAVAILABLE', buttons stay disabled

    Holds a reference to MainWindow for direct play_card / stop_playback calls,
    avoiding the signal-slot round-trip and making toggle logic self-contained.
    """

    save_requested = pyqtSignal(object)  # SearchResult

    _CARD_HEIGHT = 160

    def __init__(
        self,
        result: SearchResult,
        main_window: Optional['MainWindow'] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._result = result
        self._main_window = main_window
        self._is_playing = False

        self._setup_frame()
        self._build_ui()
        self._connect_signals()
        self._apply_state(ExtractionState.PENDING)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    @property
    def result(self) -> SearchResult:
        return self._result

    def set_ready(self, wav_path: Path) -> None:
        self._result.wav_path = wav_path
        self._result.extraction_state = ExtractionState.READY
        self._waveform.set_waveform_data(_parse_waveform(wav_path))
        self._drag_handle.set_wav_path(wav_path)
        self._apply_state(ExtractionState.READY)

    def set_failed(self) -> None:
        self._result.extraction_state = ExtractionState.FAILED
        self._apply_state(ExtractionState.FAILED)

    def set_playing(self, is_playing: bool) -> None:
        self._is_playing = is_playing
        self._play_btn.setText("PAUSE" if is_playing else "PLAY")
        self._set_border(hovered=False)

    def set_extraction_state(self, state: ExtractionState) -> None:
        self._result.extraction_state = state
        self._apply_state(state)

    # ------------------------------------------------------------------
    # Frame appearance
    # ------------------------------------------------------------------

    def _setup_frame(self) -> None:
        self.setFixedHeight(self._CARD_HEIGHT)
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self._set_border(hovered=False)

    def _set_border(self, hovered: bool = False) -> None:
        if self._is_playing:
            style = f"""
                ResultCard {{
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
                ResultCard {{
                    background-color: {COLOR_SURFACE};
                    border: 1px solid {COLOR_ACCENT};
                    border-radius: 6px;
                }}
            """
        else:
            style = f"""
                ResultCard {{
                    background-color: {COLOR_SURFACE};
                    border: 1px solid {COLOR_BORDER};
                    border-radius: 6px;
                }}
            """
        self.setStyleSheet(style)

    def enterEvent(self, event) -> None:  # noqa: N802
        self._set_border(hovered=True)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._set_border(hovered=False)
        super().leaveEvent(event)

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 8)
        root.setSpacing(0)

        self._waveform = _WaveformArea()
        root.addWidget(self._waveform)

        info = QWidget()
        info.setStyleSheet("background: transparent;")
        info_layout = QVBoxLayout(info)
        info_layout.setContentsMargins(8, 6, 8, 0)
        info_layout.setSpacing(3)

        self._title = _ElidedLabel(self._result.title)
        self._title.setStyleSheet(
            f"font-size: 12px; font-weight: bold; color: {COLOR_TEXT_PRIMARY}; background: transparent;"
        )

        ch_row = QHBoxLayout()
        ch_row.setSpacing(4)
        self._channel = QLabel(self._result.channel)
        self._channel.setStyleSheet(
            f"font-size: 11px; color: {COLOR_TEXT_SECONDARY}; background: transparent;"
        )
        self._channel.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred
        )
        self._timestamp = QLabel(f"at {_fmt_timestamp(self._result.timestamp)}")
        self._timestamp.setStyleSheet(
            f"font-size: 11px; color: {COLOR_ACCENT}; background: transparent;"
        )
        ch_row.addWidget(self._channel)
        ch_row.addWidget(self._timestamp)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(6)

        self._play_btn = QPushButton("PLAY")
        self._play_btn.setFixedHeight(26)
        self._play_btn.setMinimumWidth(52)
        self._play_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {COLOR_ACCENT};
                color: #000000;
                font-weight: bold;
                font-size: 10px;
                letter-spacing: 1px;
                padding: 3px 8px;
                border: none;
                border-radius: 4px;
            }}
            QPushButton:hover {{
                background-color: #FFFFFF;
            }}
            QPushButton:disabled {{
                background-color: #2A2A2A;
                color: #555555;
                border: none;
            }}
        """)
        self._play_btn.setToolTip("Play / pause preview")

        self._save_btn = QPushButton("SAVE")
        self._save_btn.setFixedHeight(26)
        self._save_btn.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                border: 1px solid #444444;
                color: #F0F0F0;
                font-size: 10px;
                letter-spacing: 1px;
                padding: 3px 10px;
                border-radius: 4px;
            }
            QPushButton:hover {
                border-color: #E8FF00;
                color: #E8FF00;
            }
            QPushButton:disabled {
                color: #444444;
                border-color: #2A2A2A;
            }
        """)

        self._drag_handle = _DragHandle(self._result)

        btn_row.addWidget(self._play_btn)
        btn_row.addWidget(self._save_btn)
        btn_row.addStretch()
        btn_row.addWidget(self._drag_handle)

        info_layout.addWidget(self._title)
        info_layout.addLayout(ch_row)
        info_layout.addLayout(btn_row)
        root.addWidget(info)

    def _connect_signals(self) -> None:
        self._play_btn.clicked.connect(self._on_play_clicked)
        self._save_btn.clicked.connect(self._on_save_clicked)

    # ------------------------------------------------------------------
    # Play button logic
    # ------------------------------------------------------------------

    def _on_play_clicked(self) -> None:
        if self._result.extraction_state != ExtractionState.READY:
            return
        if self._main_window is None:
            return

        key = f"{self._result.video_id}_{int(self._result.timestamp)}"

        if self._is_playing:
            self._main_window.stop_playback()
        else:
            self._main_window.play_card(key)

    # ------------------------------------------------------------------
    # Save button logic
    # ------------------------------------------------------------------

    def _on_save_clicked(self) -> None:
        if self._result.extraction_state != ExtractionState.READY:
            return
        if self._main_window is None:
            return

        from PyQt6.QtWidgets import QDialog, QMessageBox
        from ui.save_dialog import SaveDialog

        dialog = SaveDialog(
            self._result, self._main_window.db, parent=self._main_window
        )
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        values = dialog.get_values()
        try:
            self._main_window.db.save_sample(
                self._result, values['tag'], values['key'], values['bpm']
            )
        except Exception as exc:
            print(f'[save] failed: {exc}')
            QMessageBox.warning(
                self._main_window,
                "Save Failed",
                f"Could not save sample:\n{exc}",
            )
            return

        self._main_window.library_panel.refresh()
        self._save_btn.setText("SAVED")
        self._save_btn.setEnabled(False)
        self._save_btn.setStyleSheet(
            "font-size: 10px; color: #666666; border-color: #1A1A1A;"
        )

    # ------------------------------------------------------------------
    # State transitions
    # ------------------------------------------------------------------

    def _apply_state(self, state: ExtractionState) -> None:
        self._waveform.set_state(state)
        is_ready = (state == ExtractionState.READY)
        self._play_btn.setEnabled(is_ready)
        self._drag_handle.setEnabled(is_ready)


# ------------------------------------------------------------------
# Waveform area widget
# ------------------------------------------------------------------

class _WaveformArea(QWidget):
    """
    QPainter-drawn area:
      PENDING / EXTRACTING : pulsing dark bg, 'EXTRACTING…' label
      READY                : 100 #E8FF00 bars proportional to amplitude
      FAILED               : #1A1A1A bg, 'UNAVAILABLE' in #666666
    """

    _PULSE_MS = 550

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(80)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._state = ExtractionState.PENDING
        self._pulse_on = False
        self._waveform_data: list[float] = []

        self._timer = QTimer(self)
        self._timer.setInterval(self._PULSE_MS)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def set_state(self, state: ExtractionState) -> None:
        self._state = state
        if state in (ExtractionState.READY, ExtractionState.FAILED):
            self._timer.stop()
        elif not self._timer.isActive():
            self._timer.start()
        self.update()

    def set_waveform_data(self, data: list[float]) -> None:
        self._waveform_data = data
        self.update()

    def _tick(self) -> None:
        self._pulse_on = not self._pulse_on
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self.rect()

        if self._state == ExtractionState.FAILED:
            p.fillRect(rect, QColor('#1A1A1A'))
            p.setPen(QColor('#666666'))
            p.setFont(QFont('monospace', 9))
            p.drawText(rect, Qt.AlignmentFlag.AlignCenter, 'UNAVAILABLE')

        elif self._state == ExtractionState.READY:
            p.fillRect(rect, QColor('#1A1A1A'))
            if self._waveform_data:
                n = len(self._waveform_data)
                bar_w = rect.width() / n
                cy = rect.height() / 2
                max_h = cy * 0.85
                for i, amp in enumerate(self._waveform_data):
                    x = int(i * bar_w)
                    h = max(1, int(amp * max_h))
                    w = max(1, int(bar_w) - 1)
                    p.fillRect(x, int(cy - h), w, h * 2, QColor('#E8FF00'))

                # Phrase marker — the searched phrase occurs at the midpoint
                # of the 5-second clip (2.5 s in = center of the waveform)
                cx = rect.width() // 2
                label_h = 12
                p.setPen(QPen(QColor('#FFFFFF'), 2))
                p.drawLine(cx, 0, cx, rect.height() - label_h)
                p.setFont(QFont('monospace', 7))
                p.setPen(QColor('#FFFFFF'))
                p.drawText(
                    QRect(cx - 20, rect.height() - label_h, 40, label_h),
                    Qt.AlignmentFlag.AlignCenter,
                    'phrase',
                )
            else:
                p.setPen(QColor('#444444'))
                p.setFont(QFont('monospace', 9))
                p.drawText(rect, Qt.AlignmentFlag.AlignCenter, 'READY')

        else:
            bg = QColor('#242424') if self._pulse_on else QColor('#1E1E1E')
            p.fillRect(rect, bg)
            p.setPen(QColor('#444444'))
            p.setFont(QFont('monospace', 9))
            p.drawText(rect, Qt.AlignmentFlag.AlignCenter, 'EXTRACTING…')


# ------------------------------------------------------------------
# Drag-to-DAW handle
# ------------------------------------------------------------------

class _DragHandle(QLabel):
    """
    Drag-to-DAW handle. Active only when ExtractionState is READY.
    mousePressEvent initiates QDrag immediately — blocking until drop completes.
    """

    def __init__(
        self, result: SearchResult, parent: Optional[QWidget] = None
    ) -> None:
        super().__init__("≡ drag", parent)
        self._result = result
        self._wav_path: Optional[Path] = None
        self.setFixedHeight(26)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._refresh_style()

    def set_wav_path(self, path: Path) -> None:
        self._wav_path = path
        self._result.wav_path = path

    def setEnabled(self, enabled: bool) -> None:  # noqa: N802
        super().setEnabled(enabled)
        self._refresh_style()

    def _refresh_style(self) -> None:
        if self.isEnabled():
            self.setStyleSheet(f"""
                color: {COLOR_TEXT_SECONDARY};
                font-size: 11px;
                padding: 3px 10px;
                border: 1px solid {COLOR_BORDER};
                border-radius: 4px;
                background: transparent;
            """)
            self.setCursor(Qt.CursorShape.OpenHandCursor)
        else:
            self.setStyleSheet("""
                color: #2E2E2E;
                font-size: 11px;
                padding: 3px 10px;
                border: 1px solid #1E1E1E;
                border-radius: 4px;
                background: transparent;
            """)
            self.unsetCursor()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() != Qt.MouseButton.LeftButton:
            super().mousePressEvent(event)
            return

        if not self._wav_path or not self._wav_path.exists():
            print(f'[drag] WAV missing or not on disk: {self._wav_path}')
            super().mousePressEvent(event)
            return

        # MIME data — QUrl.fromLocalFile handles correct URI formatting on
        # both Windows and macOS, recognized by Ableton, FL Studio, Logic etc.
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(str(self._wav_path))])

        # Drag pixmap: 200×40, dark bg, filename in accent yellow
        pixmap = QPixmap(200, 40)
        pixmap.fill(QColor('#1A1A1A'))
        painter = QPainter(pixmap)
        painter.setPen(QColor('#E8FF00'))
        painter.setFont(QFont('monospace', 9))
        painter.drawText(
            pixmap.rect(), Qt.AlignmentFlag.AlignCenter, self._wav_path.name
        )
        painter.end()

        drag = QDrag(self)
        drag.setMimeData(mime)
        drag.setPixmap(pixmap)
        drag.setHotSpot(QPoint(100, 20))

        # exec() blocks until the user drops or cancels — expected Qt behavior
        drag.exec(Qt.DropAction.CopyAction)


# ------------------------------------------------------------------
# Eliding label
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


# ------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------

def _parse_waveform(wav_path: Path) -> list[float]:
    """
    Parse WAV PCM using only stdlib array module.
    Skips 44-byte header, reads s16le stereo, takes left channel,
    downsamples to 100 peak-amplitude points, normalizes to [0.0, 1.0].
    """
    try:
        with open(wav_path, 'rb') as f:
            f.seek(44)
            raw = f.read()

        if len(raw) < 2:
            return [0.0] * 100

        samples = _array.array('h', raw)
        left = samples[::2]
        n = len(left)
        if n == 0:
            return [0.0] * 100

        chunk = max(1, n // 100)
        points: list[float] = []
        for i in range(100):
            s = i * chunk
            e = min(s + chunk, n)
            points.append(
                float(max(abs(x) for x in left[s:e])) if s < n else 0.0
            )

        peak = max(points) or 1.0
        return [v / peak for v in points]

    except Exception as exc:
        print(f'[result_card] waveform parse error for {wav_path.name}: {exc}')
        return [0.0] * 100


def _fmt_timestamp(seconds: float) -> str:
    total = int(seconds)
    return f"{total // 60}:{total % 60:02d}"


