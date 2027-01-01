from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QPushButton, 
                             QSlider, QLabel, QComboBox, QFrame, QStyle)
from PyQt6.QtCore import Qt, pyqtSignal

class MidiPlayerPanel(QWidget):
    # Segnale emesso quando l'utente cambia la velocita'.
    speed_changed = pyqtSignal(float)
    apply_tempo_requested = pyqtSignal(int, int)
    # Segnale emesso quando l'utente clicca sulla progress bar per saltare
    # a una posizione (0-100).
    seek_requested = pyqtSignal(int)
    play_from_cursor_requested = pyqtSignal()
    count_in_changed = pyqtSignal(int)

    def __init__(self):
        super().__init__()
        self.init_ui()
        self.apply_style()

    def init_ui(self):
        main_layout = QVBoxLayout(self)
        # 1. RIDUZIONE SPAZI: Margini più piccoli e spaziatura quasi azzerata
        main_layout.setContentsMargins(10, 5, 10, 5)
        main_layout.setSpacing(2)

        # Selezione File
        self.file_combo = QComboBox()
        self.file_combo.addItem("Nessun file MIDI caricato")
        main_layout.addWidget(self.file_combo)

# Controlli di riproduzione
        playback_layout = QHBoxLayout()
        playback_layout.setContentsMargins(0, 5, 0, 5)
        
        # Pulsante Stop
        self.btn_stop = QPushButton()
        self.btn_stop.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_MediaStop))
        self.btn_stop.setFixedSize(32, 32)
        self.btn_stop.setToolTip("Stop")
        self.btn_stop.setEnabled(False)

        # Pulsante Play
        self.btn_play = QPushButton()
        self.btn_play.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_MediaPlay))
        self.btn_play.setFixedSize(32, 32)
        self.btn_play.setToolTip("Play")
        self.btn_play.setEnabled(False)

        # Pulsante Play dal cursore
        self.btn_play_cursor = QPushButton()
        self.btn_play_cursor.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_MediaSeekForward))
        self.btn_play_cursor.setFixedSize(32, 32)
        self.btn_play_cursor.setToolTip("Play dal cursore (Ctrl+Shift+Space)")
        self.btn_play_cursor.setEnabled(False)
        self.btn_play_cursor.clicked.connect(self.play_from_cursor_requested.emit)

        # Pulsante Pausa / Riprendi
        self.btn_pause = QPushButton()
        self.btn_pause.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_MediaPause))
        self.btn_pause.setFixedSize(32, 32)
        self.btn_pause.setToolTip("Pausa")
        self.btn_pause.setEnabled(False)
        
        # Slider del progresso (cliccabile per seek)
        self.progress_slider = ClickableSlider(Qt.Orientation.Horizontal)
        self.progress_slider.setRange(0, 100)
        self.progress_slider.clicked_at.connect(self.seek_requested.emit)
        
        # Aggiunta al layout (l'ordine in cui appaiono da sinistra a destra)
        playback_layout.addWidget(self.btn_stop)
        playback_layout.addWidget(self.btn_play)
        playback_layout.addWidget(self.btn_play_cursor)
        playback_layout.addWidget(self.btn_pause)
        playback_layout.addWidget(self.progress_slider)
        
        main_layout.addLayout(playback_layout)

        # Display Informazioni
        info_layout = QHBoxLayout()
        info_layout.setContentsMargins(0, 0, 0, 5)
        
        self.lbl_time = QLabel("0:00 / 0:00")
        self.lbl_time.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        
        self.lbl_tempo_display = QLabel("TEMPO 1.0x")
        self.lbl_tempo_display.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        
        self.btn_apply_tempo = QPushButton()
        self.btn_apply_tempo.setToolTip("Scrivi il nuovo tempo nel file GNU LilyPond")
        self.btn_apply_tempo.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_DialogSaveButton))
        self.btn_apply_tempo.setFixedSize(22, 22)
        self.btn_apply_tempo.setStyleSheet("QPushButton { border: 1px solid transparent; background: transparent; border-radius: 3px; } QPushButton:hover { background: #555; border-color: #777; }")
        self.btn_apply_tempo.clicked.connect(self._on_apply_tempo_clicked)
        self.btn_apply_tempo.setVisible(False)
        
        info_layout.addWidget(self.lbl_time)
        info_layout.addWidget(self.lbl_tempo_display)
        info_layout.addWidget(self.btn_apply_tempo)
        
        main_layout.addLayout(info_layout)

        # Linea di separazione estetica
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setFrameShadow(QFrame.Shadow.Sunken)
        line.setStyleSheet("background-color: #444;")
        main_layout.addWidget(line)

        # Controlli Aggiuntivi: Volume e Velocità
        sliders_layout = QHBoxLayout()
        sliders_layout.setContentsMargins(0, 5, 0, 0)
        
        self.lbl_vol_icon = QLabel("🔊")
        self.lbl_vol_icon.setToolTip("Volume")
        self.vol_slider = QSlider(Qt.Orientation.Horizontal)
        self.vol_slider.setRange(0, 100)
        self.vol_slider.setValue(80)
        self.vol_slider.setFixedWidth(100)
        self.vol_slider.setToolTip("Volume (0–100%)")
        self.lbl_vol_value = QLabel("80%")
        self.lbl_vol_value.setFixedWidth(40)
        self.lbl_vol_value.setStyleSheet("color: #aaaaaa; font-size: 11px; font-weight: bold;")

        self.lbl_speed_icon = QLabel("⚡")
        self.lbl_speed_icon.setToolTip("Velocità di riproduzione")
        self.speed_slider = QSlider(Qt.Orientation.Horizontal)
        # Scala LOGARITMICA: 1.0x al centro (slider=500).
        # 0 -> 0.5x, 250 -> 0.707x, 500 -> 1.0x, 750 -> 1.414x, 1000 -> 2.0x
        self.speed_slider.setRange(0, 1000)
        self.speed_slider.setValue(500)
        self._base_tempo = 60
        self._time_denominator = 4
        self.speed_slider.setSingleStep(10)
        self.speed_slider.setPageStep(50)
        self.speed_slider.setFixedWidth(100)
        self.speed_slider.setToolTip("Velocità (0.5x – 2.0x, 1.0x al centro)")
        self.lbl_speed_value = QLabel("1.0x")
        self.lbl_speed_value.setFixedWidth(40)
        self.lbl_speed_value.setStyleSheet("color: #aaaaaa; font-size: 11px; font-weight: bold;")

        sliders_layout.addWidget(self.lbl_vol_icon)
        sliders_layout.addWidget(self.vol_slider)
        sliders_layout.addWidget(self.lbl_vol_value)
        sliders_layout.addStretch()
        sliders_layout.addWidget(self.lbl_speed_icon)
        sliders_layout.addWidget(self.speed_slider)
        sliders_layout.addWidget(self.lbl_speed_value)
        sliders_layout.addStretch()

        self.lbl_count_in = QLabel("Count:")
        self.lbl_count_in.setToolTip("Battiti di count-in prima del MIDI")
        self.combo_count_in = QComboBox()
        self.combo_count_in.addItem("Off", 0)
        self.combo_count_in.addItem("2", 2)
        self.combo_count_in.addItem("3", 3)
        self.combo_count_in.addItem("4", 4)
        self.combo_count_in.setFixedWidth(58)
        self.combo_count_in.setToolTip("Battiti di count-in (0, 2, 3, 4)")
        if hasattr(self, "_on_count_in_changed"):
            self.combo_count_in.currentIndexChanged.connect(self._on_count_in_changed)
        sliders_layout.addWidget(self.lbl_count_in)
        sliders_layout.addWidget(self.combo_count_in)
        
        main_layout.addLayout(sliders_layout)

        # 3. LA MOLLA MAGICA: Spinge tutti gli elementi compatti verso l'alto
        main_layout.addStretch()

        # Collegamenti interni
        self.speed_slider.valueChanged.connect(self._update_speed_label)
        self.vol_slider.valueChanged.connect(self._update_volume_label)
        # Inizializza le label col valore attuale
        self._update_volume_label(self.vol_slider.value())
        self._update_speed_label(self.speed_slider.value())

    def set_playback_state(self, state):
        """Aggiorna abilitazione e icone dei pulsanti in base allo stato:
          - 'empty'   : nessun MIDI, tutti disabilitati
          - 'ready'   : MIDI pronto, Play attivo
          - 'playing' : in riproduzione, Play spento, Pausa (icona pausa) e Stop attivi
          - 'paused'  : in pausa, Pausa mostra icona play ('Riprendi')
        """
        if state == "empty":
            self.btn_play.setEnabled(False)
            self.btn_play_cursor.setEnabled(False)
            self.btn_pause.setEnabled(False)
            self.btn_stop.setEnabled(False)
            self.progress_slider.setEnabled(False)
            self.btn_pause.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_MediaPause))
            self.btn_pause.setToolTip("Pausa")
        elif state == "ready":
            self.btn_play.setEnabled(True)
            self.btn_play_cursor.setEnabled(True)
            self.btn_pause.setEnabled(False)
            self.btn_stop.setEnabled(False)
            self.progress_slider.setEnabled(True)
            self.btn_pause.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_MediaPause))
            self.btn_pause.setToolTip("Pausa")
        elif state == "playing":
            self.btn_play.setEnabled(False)
            self.btn_play_cursor.setEnabled(True)
            self.btn_pause.setEnabled(True)
            self.btn_stop.setEnabled(True)
            self.progress_slider.setEnabled(True)
            self.btn_pause.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_MediaPause))
            self.btn_pause.setToolTip("Pausa")
        elif state == "paused":
            self.btn_play.setEnabled(False)
            self.btn_play_cursor.setEnabled(True)
            self.btn_pause.setEnabled(True)
            self.btn_stop.setEnabled(True)
            self.progress_slider.setEnabled(True)
            self.btn_pause.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_MediaPlay))
            self.btn_pause.setToolTip("Riprendi")

    def _update_speed_label(self, value):
        multiplier = 2 ** ((value - 500) / 500.0)
        if hasattr(self, 'lbl_speed_value'):
            self.lbl_speed_value.setText(f"{multiplier:.1f}x")
            
        new_tempo = int(round(self._base_tempo * multiplier))
        self.lbl_tempo_display.setText(f"\\tempo {self._time_denominator} = {new_tempo} ({multiplier:.1f}x)")
        
        # Mostra il tasto applica solo se la velocità è diversa da 1.0x (500)
        if hasattr(self, 'btn_apply_tempo'):
            self.btn_apply_tempo.setVisible(abs(value - 500) > 5)
            
        self.speed_changed.emit(multiplier)

    def set_base_tempo(self, tempo, denominator=4):
        self._base_tempo = tempo
        self._time_denominator = denominator
        self._update_speed_label(self.speed_slider.value())

    def _on_apply_tempo_clicked(self):
        multiplier = 2 ** ((self.speed_slider.value() - 500) / 500.0)
        new_tempo = int(round(self._base_tempo * multiplier))
        self.apply_tempo_requested.emit(self._time_denominator, new_tempo)

    def _update_volume_label(self, value):
        if hasattr(self, 'lbl_vol_value'):
            self.lbl_vol_value.setText(f"{value}%")

    def _on_count_in_changed(self, index):
        beats = self.combo_count_in.itemData(index)
        if beats is None:
            beats = 0
        self.count_in_changed.emit(int(beats))

    def apply_theme(self, ui):
        """Applica i colori del tema al pannello MIDI.
        Chiamato da MainWindow._apply_widget_styles() al cambio tema."""
        self.setStyleSheet(f"""
            QWidget {{
                background-color: {ui['window_bg']};
                color: {ui['window_fg']};
                font-family: 'Segoe UI', Arial, sans-serif;
            }}
            QComboBox {{
                background-color: {ui['button_bg']};
                color: {ui['button_fg']};
                border: 1px solid {ui['button_border']};
                border-radius: 3px;
                padding: 4px;
            }}
            QComboBox::drop-down {{
                border: none;
                width: 18px;
                background: {ui['button_bg']};
            }}
            QComboBox QAbstractItemView {{
                background-color: {ui['menu_bg']};
                color: {ui['menu_fg']};
                selection-background-color: {ui['menu_hl_bg']};
                border: 1px solid {ui['menu_border']};
            }}
            QPushButton {{
                background-color: {ui['button_bg']};
                color: {ui['button_fg']};
                border: 1px solid {ui['button_border']};
                border-radius: 4px;
            }}
            QPushButton:hover {{
                background-color: {ui['button_hover_bg']};
            }}
            QPushButton:pressed {{
                background-color: {ui['button_pressed_bg']};
            }}
            QPushButton:disabled {{
                background-color: {ui['button_disabled_bg']};
                color: {ui['button_disabled_fg']};
                border: 1px solid {ui['button_disabled_bg']};
            }}
            QSlider::groove:horizontal {{
                border: 1px solid {ui['slider_groove']};
                height: 6px;
                background: {ui['slider_groove']};
                margin: 2px 0;
                border-radius: 3px;
            }}
            QSlider::handle:horizontal {{
                background: {ui['slider_handle']};
                border: 1px solid {ui['slider_handle_border']};
                width: 14px;
                margin: -4px 0;
                border-radius: 7px;
            }}
            QLabel {{
                font-size: 11px;
                font-weight: bold;
                color: {ui['window_fg']};
                background: transparent;
            }}
            QFrame[frameShape="4"] {{
                background-color: {ui['menu_border']};
                border: none;
                max-height: 1px;
            }}
        """)
        if hasattr(self, "lbl_count_in") and self.lbl_count_in is not None:
            self.lbl_count_in.setStyleSheet("")
        if hasattr(self, "combo_count_in") and self.combo_count_in is not None:
            self.combo_count_in.setStyleSheet("")

    def apply_style(self):
        self.setStyleSheet("""
            QWidget {
                background-color: #2b2b2b;
                color: #e0e0e0;
                font-family: 'Segoe UI', Arial, sans-serif;
            }
            QComboBox {
                background-color: #1e1e1e;
                border: 1px solid #444;
                border-radius: 3px;
                padding: 4px;
            }
            QPushButton {
                background-color: #3a3a3a;
                border: 1px solid #555;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #4a4a4a;
            }
            QPushButton:pressed {
                background-color: #2a2a2a;
            }
            QSlider::groove:horizontal {
                border: 1px solid #999;
                height: 6px;
                background: #1e1e1e;
                margin: 2px 0;
                border-radius: 3px;
            }
            QSlider::handle:horizontal {
                background: #5c85d6;
                border: 1px solid #3c65b6;
                width: 14px;
                margin: -4px 0; 
                border-radius: 7px;
            }
            QLabel {
                font-size: 11px;
                font-weight: bold;
                color: #aaaaaa;
            }
        """)


class ClickableSlider(QSlider):
    """QSlider che emette clicked_at(percent) quando l'utente clicca o
    trascina la pallina sulla barra."""
    clicked_at = pyqtSignal(int)

    def _emit_value(self, x):
        from PyQt6.QtWidgets import QStyle
        val = QStyle.sliderValueFromPosition(
            self.minimum(), self.maximum(),
            int(x), self.width()
        )
        self.clicked_at.emit(val)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._emit_value(event.position().x())
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.MouseButton.LeftButton:
            self._emit_value(event.position().x())
        super().mouseMoveEvent(event)

    def wheelEvent(self, event):
        super().wheelEvent(event)
        self.clicked_at.emit(self.value())

