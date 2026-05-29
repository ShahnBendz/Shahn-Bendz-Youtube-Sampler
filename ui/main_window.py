from typing import Optional

from PyQt6.QtCore import QObject, QSize, Qt, pyqtSignal
from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer
from PyQt6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QLineEdit,
    QMainWindow, QPushButton, QScrollArea, QSizePolicy,
    QSpacerItem, QVBoxLayout, QWidget,
)
from PyQt6.QtCore import QUrl

from config import (
    COLOR_ACCENT, COLOR_TEXT_SECONDARY,
    SEARCH_RESULTS_PER_PAGE, WINDOW_MIN_HEIGHT, WINDOW_WIDTH,
)
from core.db import Database
from core.extraction_queue import ExtractionQueue
from core.models import SearchResult
from core.search_worker import SearchWorker
from ui.library_panel import LibraryPanel
from ui.result_card import ResultCard


class _ExtractionBridge(QObject):
    """
    Marshals extraction callbacks from worker threads → main thread.
    Emitting a Qt signal from any thread is safe; the auto connection
    delivers the slot call on the receiver object's thread (main thread).
    This is equivalent to QMetaObject.invokeMethod with QueuedConnection.
    """
    extraction_done = pyqtSignal(object, bool)  # (SearchResult, success)


class MainWindow(QMainWindow):
    def __init__(self, db: Optional[Database] = None) -> None:
        super().__init__()
        self.db: Database = db or Database()
        self.setWindowTitle("Shahn Bendz YouTube Sampler")
        self.setMinimumSize(QSize(WINDOW_WIDTH, WINDOW_MIN_HEIGHT))
        self.resize(WINDOW_WIDTH, 820)

        # Search state
        self._search_worker: Optional[SearchWorker] = None
        self._current_phrase: str = ""
        self._card_count: int = 0
        self._displayed_count: int = 0
        self._pending_results: list[SearchResult] = []
        self._card_registry: dict[str, ResultCard] = {}  # key: "{video_id}_{int(timestamp)}"

        # Extraction
        self._bridge = _ExtractionBridge()
        self._bridge.extraction_done.connect(self._on_extraction_complete)
        self._extraction_queue = ExtractionQueue(
            on_complete=lambda r, ok: self._bridge.extraction_done.emit(r, ok)
        )

        # Playback — single shared player, never instantiated more than once
        self._player = QMediaPlayer()
        self._audio_output = QAudioOutput()
        self._player.setAudioOutput(self._audio_output)
        self._audio_output.setVolume(1.0)
        self._playing_card: Optional[ResultCard] = None
        self._player.playbackStateChanged.connect(self._on_playback_state_changed)
        self._player.errorOccurred.connect(self._on_player_error)

        self._build_ui()
        self._connect_signals()

    def closeEvent(self, event) -> None:  # noqa: N802
        self._extraction_queue.stop()
        super().closeEvent(event)

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        root = QWidget()
        self.setCentralWidget(root)

        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        root_layout.addWidget(self._build_main_panel(), stretch=1)
        self.library_panel = LibraryPanel(self.db, self)
        root_layout.addWidget(self.library_panel)

    def _build_main_panel(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(24, 24, 24, 16)
        layout.setSpacing(14)

        wordmark = QLabel("SHAHN BENDZ YOUTUBE SAMPLER")
        wordmark.setStyleSheet("""
            font-size: 32px;
            color: #FFFFFF;
            font-weight: bold;
        """)
        layout.addWidget(wordmark)

        search_row = QHBoxLayout()
        search_row.setSpacing(8)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("search a phrase...")
        self.search_input.setMinimumHeight(46)
        self.search_input.setStyleSheet("""
            QLineEdit {
                font-size: 16px;
                padding: 10px 16px;
                border-top: 1px solid #2A2A2A;
                border-left: 1px solid #2A2A2A;
                border-right: 1px solid #2A2A2A;
                border-bottom: 1px solid #2A2A2A;
                border-radius: 4px;
                background-color: #1A1A1A;
                color: #F0F0F0;
            }
            QLineEdit:focus {
                border-top: 1px solid #2A2A2A;
                border-left: 1px solid #2A2A2A;
                border-right: 1px solid #2A2A2A;
                border-bottom: 2px solid #E8FF00;
            }
        """)

        self.search_button = QPushButton("SEARCH")
        self.search_button.setMinimumHeight(46)
        self.search_button.setMinimumWidth(110)
        self.search_button.setStyleSheet(f"""
            QPushButton {{
                font-size: 12px;
                letter-spacing: 2px;
                font-weight: bold;
            }}
            QPushButton:hover {{
                background-color: {COLOR_ACCENT};
                color: #0D0D0D;
                border-color: {COLOR_ACCENT};
            }}
        """)

        search_row.addWidget(self.search_input)
        search_row.addWidget(self.search_button)
        layout.addLayout(search_row)

        self.status_label = QLabel("")
        self.status_label.setTextFormat(Qt.TextFormat.RichText)
        self.status_label.setStyleSheet(
            f"color: {COLOR_TEXT_SECONDARY}; font-size: 11px;"
        )
        layout.addWidget(self.status_label)

        # Scroll area
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll_area.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )

        self.results_container = QWidget()
        outer = QVBoxLayout(self.results_container)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self._cards_widget = QWidget()
        self.results_layout = QVBoxLayout(self._cards_widget)
        self.results_layout.setContentsMargins(0, 0, 8, 0)
        self.results_layout.setSpacing(4)

        outer.addWidget(self._cards_widget)
        outer.addItem(
            QSpacerItem(0, 0, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding)
        )

        self.scroll_area.setWidget(self.results_container)
        layout.addWidget(self.scroll_area, stretch=1)

        self.load_more_button = QPushButton("LOAD MORE")
        self.load_more_button.setMinimumHeight(38)
        self.load_more_button.setVisible(False)
        layout.addWidget(self.load_more_button)

        return panel

    # ------------------------------------------------------------------
    # Signal wiring
    # ------------------------------------------------------------------

    def _connect_signals(self) -> None:
        self.search_button.clicked.connect(self._on_search)
        self.search_input.returnPressed.connect(self._on_search)
        self.load_more_button.clicked.connect(self._on_load_more)

    # ------------------------------------------------------------------
    # Search lifecycle
    # ------------------------------------------------------------------

    def _on_search(self) -> None:
        phrase = self.search_input.text().strip()
        if not phrase:
            return

        if self._search_worker and self._search_worker.isRunning():
            self._search_worker.cancel()
            self._search_worker.result_found.disconnect()
            self._search_worker.search_complete.disconnect()
            self._search_worker.search_failed.disconnect()
            self._search_worker.status_update.disconnect()

        self.stop_playback()

        self._current_phrase = phrase
        self._card_count = 0
        self._displayed_count = 0
        self._pending_results = []
        self.clear_results()
        self.show_load_more(False)
        self.set_status(f'searching for "{phrase}"…')
        self.set_search_enabled(False)

        worker = SearchWorker(phrase)
        worker.result_found.connect(self._on_result_found)
        worker.search_complete.connect(self._on_search_complete)
        worker.search_failed.connect(self._on_search_failed)
        worker.status_update.connect(self.set_status)
        self._search_worker = worker
        worker.start()

    def _on_result_found(self, result: SearchResult) -> None:
        # Enqueue for extraction immediately — WAV must be ready before user drags
        self._extraction_queue.enqueue(result)

        if self._displayed_count < SEARCH_RESULTS_PER_PAGE:
            self._add_card(result)
            self._displayed_count += 1
        else:
            self._pending_results.append(result)

    def _on_search_complete(self, total: int) -> None:
        import html as _html
        self.set_search_enabled(True)
        phrase_html = (
            f'<span style="color:#E8FF00">{_html.escape(self._current_phrase)}</span>'
        )
        if total == 0:
            self.set_status(
                f'no results found for {phrase_html} — try a different phrase.'
            )
        else:
            if self._pending_results:
                extra = (
                    f' &nbsp;·&nbsp; '
                    f'<span style="color:#E8FF00">'
                    f'{len(self._pending_results)} more available'
                    f'</span>'
                )
            else:
                extra = ''
            self.set_status(
                f'{total} result(s) found for {phrase_html}{extra}'
            )
        self.show_load_more(bool(self._pending_results))

    def _on_search_failed(self, error: str) -> None:
        self.set_status(error)
        self.set_search_enabled(True)

    def _on_load_more(self) -> None:
        batch = self._pending_results[:SEARCH_RESULTS_PER_PAGE]
        self._pending_results = self._pending_results[SEARCH_RESULTS_PER_PAGE:]
        for result in batch:
            self._add_card(result)
            self._displayed_count += 1
        self.show_load_more(bool(self._pending_results))

    # ------------------------------------------------------------------
    # Extraction callbacks (always called on main thread via bridge signal)
    # ------------------------------------------------------------------

    def _on_extraction_complete(self, result: SearchResult, success: bool) -> None:
        card = self.get_card(result)
        if card is None:
            return  # Search was cleared before extraction finished

        if success and result.wav_path and result.wav_path.exists():
            card.set_ready(result.wav_path)
        else:
            card.set_failed()

    # ------------------------------------------------------------------
    # Card management
    # ------------------------------------------------------------------

    def _add_card(self, result: SearchResult) -> ResultCard:
        card = ResultCard(result, main_window=self)
        card.save_requested.connect(self._on_save_requested)
        self.results_layout.addWidget(card)
        self._card_count += 1
        self._card_registry[_card_key(result)] = card
        return card

    def get_card(self, result: SearchResult) -> Optional[ResultCard]:
        """Look up a card by its unique (video_id, timestamp) key."""
        return self._card_registry.get(_card_key(result))

    # ------------------------------------------------------------------
    # Playback — public API called directly by ResultCard
    # ------------------------------------------------------------------

    def play_from_path(self, wav_path, card_ref) -> None:
        """
        Core playback primitive — used by both ResultCard and LibrarySampleCard.
        Stops any current playback, then plays wav_path and marks card_ref as playing.
        """
        self.stop_playback()
        if not wav_path or not wav_path.exists():
            print(f'[playback] WAV missing: {wav_path}')
            return
        self._player.setSource(QUrl.fromLocalFile(str(wav_path)))
        self._player.play()
        self._playing_card = card_ref
        card_ref.set_playing(True)

    def play_card(self, video_id_timestamp: str) -> None:
        """Play a search-result card identified by its registry key."""
        card = self._card_registry.get(video_id_timestamp)
        if card is None:
            return
        wav = card.result.wav_path
        if not wav or not wav.exists():
            print(f'[playback] WAV missing for {video_id_timestamp}: {wav}')
            card.set_failed()
            return
        self.play_from_path(wav, card)

    def stop_playback(self) -> None:
        """Stop the player and clear the playing-card reference."""
        self._player.stop()
        if self._playing_card is not None:
            self._playing_card.set_playing(False)
            self._playing_card = None

    def _on_playback_state_changed(
        self, state: QMediaPlayer.PlaybackState
    ) -> None:
        if state == QMediaPlayer.PlaybackState.StoppedState:
            self.stop_playback()

    def _on_player_error(
        self, error: QMediaPlayer.Error, error_string: str
    ) -> None:
        print(f'[playback] QMediaPlayer error: {error_string}')
        self.stop_playback()

    def _on_save_requested(self, result: SearchResult) -> None:
        pass  # Module 6

    # ------------------------------------------------------------------
    # Public helpers
    # ------------------------------------------------------------------

    def set_status(self, text: str) -> None:
        self.status_label.setText(text)

    def set_search_enabled(self, enabled: bool) -> None:
        self.search_button.setEnabled(enabled)
        self.search_input.setEnabled(enabled)

    def clear_results(self) -> None:
        while self.results_layout.count() > 0:
            item = self.results_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self._card_count = 0
        self._card_registry.clear()

    def show_load_more(self, visible: bool) -> None:
        self.load_more_button.setVisible(visible)


def _card_key(result: SearchResult) -> str:
    """Unique registry key — supports multiple clips from the same video."""
    return f"{result.video_id}_{int(result.timestamp)}"
