"""
Lettore MIDI integrato
"""

from PyQt6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QSlider, QFileDialog
from PyQt6.QtCore import Qt, QThread, pyqtSignal, QTimer
import mido
import os
import threading
import time  # <-- Aggiunto per la gestione ad alta precisione del ritmo


# --- LOG DIAGNOSTICA (attivabili con GALILEVI_DEBUG=1) ---
import os as _os_dbg
_DEBUG_DIAG = _os_dbg.environ.get("GALILEVI_DEBUG", "0") == "1"

def _dprint(*args, **kwargs):
    """print() solo se GALILEVI_DEBUG=1 e' impostata."""
    if _DEBUG_DIAG:
        print(*args, **kwargs)
# --------------------------------------------------------



class TimeMap:
    """Gestisce la mappatura esatta tempo -> (misura, battito)."""
    def __init__(self):
        self.events = [] # Lista di tuple: (time_sec, measure, beat, beat_type)
        self.idx = 0

    def add_event(self, time_sec, measure, beat, beat_type=4):
        self.events.append((time_sec, measure, beat, beat_type))
        self.events.sort(key=lambda x: x[0])

    def get_position(self, current_time, latency_comp=0.0):
        """Ritorna (measure, beat, beat_type) dato un tempo corrente."""
        # Compensazione di latenza (l'anticipo audio)
        effective_time = max(0.0, current_time - latency_comp)
        
        # Avanza l'indice solo se il tempo supera l'evento successivo
        # Questo elimina lo sfarfallio (isteresi)
        while self.idx + 1 < len(self.events) and effective_time >= self.events[self.idx + 1][0]:
            self.idx += 1
            
        if self.idx < len(self.events):
            _, m, b, bt = self.events[self.idx]
            return m, b, bt
        return 1, 1, 4

    def reset(self):
        self.idx = 0

class MIDIPlayer(QThread):
    position_changed = pyqtSignal(int)
    note_event = pyqtSignal(int, int)  # (note_index, note_number)
    note_event_timed = pyqtSignal(int, int, float, float)  # (idx, num, elapsed, total)
    total_notes = pyqtSignal(int)  # Total number of notes
    time_changed = pyqtSignal(int, int)  # (secondi_trascorsi, secondi_totali)
    finished = pyqtSignal()
    
    def __init__(self, midi_file):
        super().__init__()
        self.midi_file = midi_file
        self.is_playing = False
        self.is_paused = False
        self._state_lock = threading.Lock()
        self._panic_requested = False
        self.mid = None
        self.messages = []
        self.port = None
        self.port_lock = threading.Lock()
        
        self.volume_multiplier = 0.8
        self.speed_multiplier = 1.0
        # Richiesta di seek: None = nessuna, altrimenti percentuale (0-100)
        self.seek_percent = None
        self.seek_lock = threading.Lock()
        self.count_in_beats = 0

    def request_seek(self, percent):
        """Richiede un salto alla percentuale specificata (0-100).
        Il loop di riproduzione lo rilevera' alla prossima iterazione."""
        with self.seek_lock:
            self.seek_percent = max(0, min(100, percent))

    def _compute_seek_target(self, percent):
        """Ritorna (indice_messaggio, elapsed_time, note_già_suonate)
        corrispondenti alla percentuale del brano."""
        if not self.mid or not self.messages:
            return 0, 0.0, 0
        total_time = self.mid.length
        if total_time <= 0:
            return 0, 0.0, 0
        target_time = (percent / 100.0) * total_time

        cumulative = 0.0
        for idx, msg in enumerate(self.messages):
            # il tempo del messaggio e' il delay PRIMA dell'evento
            cumulative += msg.time
            if cumulative >= target_time:
                # Usa la lista slot_times pre-calcolata per contare
                # gli slot effettivamente emessi fino a questo istante.
                slot_times = getattr(self, 'slot_times', [])
                notes_played = sum(1 for t in slot_times if t <= cumulative)
                return idx, cumulative - msg.time, notes_played
        # Fine brano
        slot_times = getattr(self, 'slot_times', [])
        return len(self.messages) - 1, cumulative, len(slot_times)

    def panic(self):
        with self.port_lock: 
            if self.port:
                try:
                    for channel in range(16):
                        self.port.send(mido.Message('control_change', channel=channel, control=123, value=0))
                        self.port.send(mido.Message('control_change', channel=channel, control=120, value=0))
                        self.port.send(mido.Message('control_change', channel=channel, control=64, value=0))
                except Exception:
                    pass

    def set_volume(self, value):
        self.volume_multiplier = value / 100.0

    def set_speed(self, multiplier):
        self.speed_multiplier = multiplier

    def set_count_in(self, beats):
        self.count_in_beats = max(0, int(beats))

    def get_musical_time(self):
        """Ritorna il tempo musicale interpolato (preciso al ms).
        
        Usa l'ultimo anchor musicale + il delta wall clock dall'ultimo
        messaggio. Cosi' il display e' preciso al millisecondo anche
        tra un messaggio MIDI e l'altro.
        """
        if not getattr(self, 'is_playing', False):
            return getattr(self, 'musical_time', 0.0)
        try:
            dt = time.perf_counter() - self._wall_anchor
            # Clamp: non superare il prossimo messaggio (evita overshoot)
            if dt < 0:
                dt = 0
            return self._musical_anchor + dt * getattr(self, 'speed_multiplier', 1.0)
        except Exception:
            return getattr(self, 'musical_time', 0.0)

    def run(self):
        try:
            self.mid = mido.MidiFile(self.midi_file)
            print(f"MIDI loaded, tracks: {len(self.mid.tracks)}")
            
            try:
                available_ports = mido.get_output_names()
                chosen_port = None
                for port_name in available_ports:
                    if "FLUID" in port_name.upper():
                        chosen_port = port_name
                        break
                if not chosen_port:
                    for port_name in available_ports:
                        if "Through" not in port_name:
                            chosen_port = port_name
                            break
                if not chosen_port and available_ports:
                    chosen_port = available_ports[0]
                self.port = mido.open_output(chosen_port)
            except Exception as e:
                print(f"Errore apertura porta MIDI: {e}")
                self.port = None
            
            self.messages = list(self.mid)

            # Conta i "momenti" (time slot) raggruppando le note che
            # iniziano nello stesso istante (con tolleranza 5ms).
            # Necessario per MIDI multi-strumento: GNU LilyPond puo' generare
            # i time di piu' strumenti con micro-differenze (es. 0ms, 1ms,
            # 2ms) anche se suonano "insieme".
            SLOT_TOLERANCE_SEC = 0.005  # 5ms
            # Pre-calcola la lista esatta dei tempi in cui emettere un
            # note_event. Durante il playback useremo QUESTA lista invece
            # di ricalcolare la soglia, cosi' conteggio ed emissione
            # sono garantiti identici.
            self.slot_times = []
            cumulative_time = 0.0
            last_slot_time = None
            for msg in self.messages:
                cumulative_time += msg.time
                if msg.type == 'note_on' and msg.velocity > 0:
                    if (last_slot_time is None
                            or (cumulative_time - last_slot_time) > SLOT_TOLERANCE_SEC):
                        self.slot_times.append(cumulative_time)
                        last_slot_time = cumulative_time

            total_slots = len(self.slot_times)
            # Tempo "musicale" = tempo dell'ultimo slot (non la durata
            # del file MIDI, che puo' contenere silenzio finale).
            self.total_time_musical = self.slot_times[-1] if self.slot_times else self.mid.length
            self.elapsed_time = 0.0
            self.musical_time = 0.0  # tempo musicale (senza jitter wall)
            self.last_msg_time = 0.0  # tempo assoluto dell'ultimo msg
            self._musical_anchor = 0.0  # tempo musicale all'ultimo msg
            self._wall_anchor = time.perf_counter()  # wall all'ultimo msg
            self.last_emitted_idx = 0
            _dprint(f"[DIAG] MIDI: total_slots={total_slots}, "
                  f"total_time_musical={self.total_time_musical:.2f}s "
                  f"(file length={self.mid.length:.2f}s)")
            self.total_notes.emit(total_slots)
            total_notes = total_slots

            if total_notes == 0:
                print("No notes found in MIDI file")
                self.finished.emit()
                return

            current_note = 0
            in_slot = False
            last_emit_time = None
            
            total_time = self.mid.length
            elapsed_time = 0.0
            last_emitted_sec = -1
            self.time_changed.emit(0, int(total_time))

            if self.count_in_beats > 0 and self.is_playing:
                with self.seek_lock:
                    init_seek_pct = self.seek_percent
                target_seek_time = 0.0
                if init_seek_pct is not None and self.mid and getattr(self.mid, "length", 0) > 0:
                    target_seek_time = (init_seek_pct / 100.0) * self.mid.length
                tempo = 500000
                acc_time = 0.0
                for m in self.messages:
                    acc_time += getattr(m, "time", 0.0)
                    if acc_time > target_seek_time:
                        break
                    if m.is_meta and m.type == "set_tempo":
                        tempo = m.tempo
                beat_sec = (tempo / 1_000_000.0) / max(0.05, self.speed_multiplier)
                click_vel = max(1, min(127, int(100 * self.volume_multiplier)))
                for b in range(self.count_in_beats):
                    while self.is_paused and self.is_playing:
                        self.msleep(50)
                    if not self.is_playing:
                        break
                    note = 76 if b == 0 else 77
                    with self.port_lock:
                        if self.port:
                            try:
                                self.port.send(mido.Message("note_on", channel=9, note=note, velocity=click_vel))
                            except Exception:
                                pass
                    beat_start = time.perf_counter()
                    while (time.perf_counter() - beat_start) < beat_sec:
                        if not self.is_playing:
                            break
                        time.sleep(min(0.01, beat_sec - (time.perf_counter() - beat_start)))
                    with self.port_lock:
                        if self.port:
                            try:
                                self.port.send(mido.Message("note_off", channel=9, note=note, velocity=0))
                            except Exception:
                                pass
                if not self.is_playing:
                    return
            
            # Refactor v5 (drift fix): usa perf_counter come orologio assoluto.
            # msg_time_cumulative = tempo musicale (nominale, compensato).
            # elapsed_time = wall clock (viewer usa questo).
            import time as _time
            play_start_wall = _time.perf_counter()
            seek_offset_wall = 0.0
            msg_time_cumulative = 0.0
            wall_target_accum = 0.0
            _speed_at_ref = self.speed_multiplier
            
            msg_index = 0
            while msg_index < len(self.messages):
                while self.is_paused and self.is_playing:
                    self.msleep(50)

                if not self.is_playing:
                    break

                # --- 0. CONTROLLO SEEK ---
                with self.seek_lock:
                    sp = self.seek_percent
                    self.seek_percent = None
                if sp is not None:
                    new_idx, new_elapsed, new_notes = self._compute_seek_target(sp)
                    msg_index = new_idx
                    elapsed_time = new_elapsed
                    # Riallinea wall_target_accum e play_start_wall al nuovo
                    # elapsed (musical). Cosi' dopo il seek il prossimo target
                    # e' wall_start + (elapsed/speed) + adjusted.
                    wall_target_accum = new_elapsed / self.speed_multiplier
                    play_start_wall = _time.perf_counter() - wall_target_accum
                    self.elapsed_time = elapsed_time
                    current_note = new_notes
                    # Ferma le note in corso per evitare note "appese"
                    self.panic()
                    # Aggiorna UI tempo e progress
                    self.time_changed.emit(int(elapsed_time), int(total_time))
                    last_emitted_sec = int(elapsed_time)
                    progress = int((current_note / total_notes) * 100) if total_notes else 0
                    self.position_changed.emit(progress)
                    continue  # ricomincia pulito, senza suonare il msg corrente

                if msg_index >= len(self.messages):
                    break
                msg = self.messages[msg_index]
                msg_index += 1

                # Rileva cambio velocita': riallinea wall_target_accum
                # per evitare il salto del viewer al cambio speed.
                cur_speed = self.speed_multiplier
                if cur_speed != _speed_at_ref:
                    elapsed_now = elapsed_time  # musical accumulato (preciso)
                    play_start_wall = _time.perf_counter() - elapsed_now / cur_speed
                    wall_target_accum = elapsed_now / cur_speed
                    _speed_at_ref = cur_speed

                # --- 1. PRIMA DI TUTTO ASPETTIAMO IL TEMPO ESATTO (Zero-Drift) ---
                if msg.time > 0:
                    adjusted_time = msg.time / self.speed_multiplier
                    # Target ASSOLUTO: compensa overshoot di time.sleep
                    # (ogni wait successivo non accumula errore).
                    target_time = (play_start_wall + wall_target_accum
                                   + adjusted_time)
                    interrupted_by_seek = False
                    
                    while True:
                        now = time.perf_counter()
                        if now >= target_time:
                            break
                        if not self.is_playing:
                            break
                        with self.seek_lock:
                            if self.seek_percent is not None:
                                interrupted_by_seek = True
                                break
                        if self.is_paused:
                            pause_start = time.perf_counter()
                            while self.is_paused and self.is_playing:
                                if self._consume_panic_request():
                                    self.panic()
                                self.msleep(20)
                            pause_delta = time.perf_counter() - pause_start
                            target_time += pause_delta
                            play_start_wall += pause_delta
                            self.elapsed_time = (time.perf_counter() - play_start_wall) * self.speed_multiplier
                            continue
                        # elapsed per viewer = wall_elapsed * speed
                        # (segue la velocita' del player, come l'audio)
                        self.elapsed_time = ((now - play_start_wall)
                                             * self.speed_multiplier)
                        sleep_chunk = min(0.01, target_time - now)
                        if sleep_chunk > 0:
                            time.sleep(sleep_chunk)
                    
                    if interrupted_by_seek:
                        continue
                    
                    wall_target_accum += adjusted_time
                    elapsed_time += msg.time  # musical (accumulato)
                    self.elapsed_time = elapsed_time  # musical (viewer)
                    self.musical_time = elapsed_time  # tempo musicale (per display)
                    self.last_msg_time = elapsed_time  # tempo assoluto (per display)
                    self._musical_anchor = elapsed_time
                    self._wall_anchor = time.perf_counter()
                    in_slot = False
                    current_sec = int(elapsed_time)
                    if current_sec != last_emitted_sec:
                        self.time_changed.emit(current_sec, int(total_time))
                        last_emitted_sec = current_sec
                # -----------------------------------------------------------------

                # --- 2. POI INVIAMO LA NOTA ---
                if not msg.is_meta:
                    with self.port_lock:
                        if self.port:
                            if msg.type == 'note_on':
                                original_velocity = msg.velocity
                                new_velocity = int(original_velocity * self.volume_multiplier)
                                new_velocity = max(0, min(127, new_velocity))
                                
                                msg_copy = msg.copy(velocity=new_velocity)
                                self.port.send(msg_copy)
                            else:
                                self.port.send(msg)
                
                # --- 3. INFINE AGGIORNIAMO L'INTERFACCIA ---
                # Emetti un note_event per ogni slot il cui tempo e' stato
                # raggiunto. Usa la lista pre-calcolata `slot_times` per
                # garantire che il numero di emit sia identico a total_notes.
                while (current_note < len(self.slot_times)
                       and elapsed_time >= self.slot_times[current_note] - 0.001):
                    progress = int((current_note / total_notes) * 100)
                    self.last_emitted_idx = current_note
                    self.note_event.emit(current_note, 0)
                    self.note_event_timed.emit(current_note, 0,
                                               float(self.elapsed_time), float(total_time))
                    self.position_changed.emit(progress)
                    current_note += 1

                # Reset di in_slot al prossimo messaggio con time > 0
                # (fatto all'inizio del loop sotto, subito dopo il check)

            print(f"[EXIT] while principale uscito: "
                  f"msg_index={msg_index}/{len(self.messages)} "
                  f"elapsed={elapsed_time:.2f}s is_playing={self.is_playing} "
                  f"current_note={current_note}/{len(self.slot_times)}")

            # SVUOTAMENTO FINALE: emetti gli slot rimanenti SOLO se il playback
            # è terminato in modo naturale (non per stop manuale).
            # Se l'utente ha premuto Stop (is_playing=False), saltiamo del
            # tutto: evita di emettere centinaia di eventi in raffica che
            # causano lag nell'UI.
            if self.is_playing:
                while (current_note < len(self.slot_times)
                       and self.is_playing):
                    progress = int((current_note / total_notes) * 100) if total_notes else 100
                    self.note_event.emit(current_note, 0)
                    self.note_event_timed.emit(current_note, 0,
                                               float(self.elapsed_time), float(total_time))
                    self.position_changed.emit(progress)
                    current_note += 1
                self.time_changed.emit(int(total_time), int(total_time))
            print(f"Playback completed, {current_note} notes played "
                  f"(is_playing={self.is_playing})")
                    
        except Exception as e:
            print(f"Error playing MIDI: {e}")
        finally:
            try:
                self.panic()
            except Exception:
                pass
            with self.port_lock:
                if getattr(self, 'port', None) is not None:
                    try:
                        self.port.close()
                    except Exception:
                        pass
                    self.port = None
            self.finished.emit()
            
    def request_panic(self):
        with self._state_lock:
            self._panic_requested = True

    def _consume_panic_request(self):
        with self._state_lock:
            if self._panic_requested:
                self._panic_requested = False
                return True
            return False

    def stop(self):
        with self._state_lock:
            self.is_playing = False
            self.is_paused = False
            self._panic_requested = True

    def pause(self):
        with self._state_lock:
            self.is_paused = True
            self._panic_requested = True

    def resume(self):
        with self._state_lock:
            self.is_paused = False

class MIDIViewer(QWidget):
    """Controller MIDI: gestisce la riproduzione, il timing e lo stato.

    Non ha UI propria (i pulsanti sono in MidiPlayerPanel). Espone segnali
    per la UI e metodi play/pause/stop/load/clear. Il nome storico e'
    mantenuto per compatibilita' con main_window.
    """
    midi_progress = pyqtSignal(int)
    note_played = pyqtSignal(int, int)
    note_played_timed = pyqtSignal(int, int, float, float)
    playback_finished_signal = pyqtSignal()
    time_changed = pyqtSignal(int, int)
    # Stato del player per la UI esterna (MidiPlayerPanel):
    #   "empty" | "ready" | "playing" | "paused"
    state_changed = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.current_midi = None
        self.player = None
        self.pdf_viewer = None
        self.total_notes_count = 1

        self._current_volume = 80
        self._current_speed = 1.0
        self._count_in_beats = 0
        # Tempo totale in secondi (memorizzato per non perderlo a fine brano)
        self._total_time = 0
        # Posizione di seek richiesta quando il player era fermo: verra'
        # applicata al prossimo Play. None = nessuna.
        self._pending_seek_percent = None

    def set_pdf_viewer(self, pdf_viewer):
        self.pdf_viewer = pdf_viewer

    def load_midi(self, midi_path):
        # Se stiamo cambiando MIDI mentre uno sta suonando (o e' in pausa),
        # ferma pulito il player precedente. Altrimenti il vecchio thread
        # continua a suonare in background, la UI si disallinea e Stop/
        # Pausa non funzionano piu'.
        if self.player is not None:
            old_p = self.player
            self.player = None
            for sig, slot in (
                (old_p.note_event, self.on_note_event),
                (old_p.note_event_timed, self.on_note_event_timed),
                (old_p.total_notes, self.on_total_notes),
                (old_p.time_changed, self._on_time_changed),
                (old_p.finished, self.playback_finished),
            ):
                try:
                    sig.disconnect(slot)
                except (TypeError, RuntimeError):
                    pass
            try:
                if old_p.isRunning():
                    old_p.stop()
            except Exception:
                pass

        self.current_midi = midi_path
        self._pending_seek_percent = None
        if os.path.exists(midi_path):
            # Leggi subito la durata del file MIDI, cosi' il display del
            # tempo mostra "0:00 / 3:45" fin da subito (prima del Play).
            try:
                import mido
                mid = mido.MidiFile(midi_path)
                self._total_time = int(mid.length)
            except Exception:
                self._total_time = 0
            self.time_changed.emit(0, self._total_time)
            self.state_changed.emit("ready")
        else:
            self._total_time = 0
            self.time_changed.emit(0, 0)
            self.state_changed.emit("empty")

    def play_midi(self):
        if self.current_midi and os.path.exists(self.current_midi):
            old_player = self.player
            if old_player is not None:
                for sig, slot in (
                    (old_player.note_event, self.on_note_event),
                    (old_player.note_event_timed, self.on_note_event_timed),
                    (old_player.total_notes, self.on_total_notes),
                    (old_player.time_changed, self._on_time_changed),
                    (old_player.finished, self.playback_finished),
                ):
                    try:
                        sig.disconnect(slot)
                    except (TypeError, RuntimeError):
                        pass

                if old_player.isRunning():
                    old_player.stop()
                    try:
                        old_player.wait(100)
                    except Exception:
                        pass

                self.player = None

            self.player = MIDIPlayer(self.current_midi)
            self.player.set_volume(self._current_volume)
            self.player.set_speed(self._current_speed)
            self.player.set_count_in(self._count_in_beats)

            self.player.note_event.connect(self.on_note_event)
            self.player.note_event_timed.connect(self.on_note_event_timed)
            self.player.total_notes.connect(self.on_total_notes)
            self.player.time_changed.connect(self._on_time_changed)
            self.player.finished.connect(self.playback_finished)

            # Applica la posizione di seek richiesta prima del Play
            if self._pending_seek_percent is not None:
                self.player.request_seek(self._pending_seek_percent)
                self._pending_seek_percent = None

            self.player.is_playing = True
            self.player.start()

            # Timer a 30fps per aggiornare la barra in modo fluido.
            # Legge elapsed_time/total_time_musical dal player a ogni tick.
            if not hasattr(self, '_tick_timer') or self._tick_timer is None:
                self._tick_timer = QTimer(self)
                self._tick_timer.setInterval(33)  # ~30 fps
                self._tick_timer.timeout.connect(self._on_tick)
            self._tick_timer.start()
            pass

            if self.pdf_viewer:
                self.pdf_viewer.show_midi_progress()
            self.state_changed.emit("playing")
        else:
            self.state_changed.emit("empty")

    def on_note_event(self, note_index, note_number):
        self._last_note_index = note_index
        total_notes = getattr(self, 'total_notes_count', 1) or 1
        self.note_played.emit(note_index, total_notes)
        if self.pdf_viewer:
            self.midi_progress.emit(int((note_index / total_notes) * 100))

    def on_note_event_timed(self, note_index, note_number, elapsed, total_time):
        # Non emettiamo piu' qui: il timer _on_tick lo fa a 30fps.
        pass

    def _on_tick(self):
        player = self.player
        if player is None or not player.isRunning():
            if hasattr(self, "_tick_timer") and self._tick_timer is not None:
                self._tick_timer.stop()
            return

        state_lock = getattr(player, "_state_lock", None)
        if state_lock is not None:
            with state_lock:
                is_playing = getattr(player, "is_playing", False)
                is_paused = getattr(player, "is_paused", False)
        else:
            is_playing = getattr(player, "is_playing", False)
            is_paused = getattr(player, "is_paused", False)

        if not is_playing or is_paused:
            return

        total = float(
            getattr(self, "_total_time", 0.0)
            or getattr(player, "total_time_musical", 0.0)
            or 0.0
        )
        elapsed = float(getattr(player, "elapsed_time", 0.0) or 0.0)
        if elapsed < 0.0:
            elapsed = 0.0
        if total > 0.0 and elapsed > total:
            elapsed = total

        if hasattr(self, "time_changed"):
            self.time_changed.emit(elapsed, total)

        pdf_viewer = getattr(self, "pdf_viewer", None)
        if pdf_viewer is not None and total > 0.0:
            idx = int(getattr(self, "_last_note_index", 0) or 0)
            tn = int(getattr(self, "total_notes_count", 1) or 1)
            try:
                pdf_viewer.update_note_position_timed(idx, tn, elapsed, total)
            except Exception as e:
                print(f"[TICK] errore: {e}")

    def on_total_notes(self, total_notes):
        self.total_notes_count = total_notes or 1

    def seek_midi(self, percent):
        """Salta alla posizione percentuale del brano corrente.
        Se il player non sta suonando, la richiesta viene memorizzata e
        applicata al prossimo Play. In ogni caso aggiorna il display del
        tempo con la posizione scelta."""
        percent = max(0, min(100, percent))
        if self.player and self.player.isRunning():
            self.player.request_seek(percent)
        else:
            self._pending_seek_percent = percent
        # Aggiorna SEMPRE il display del tempo con la posizione scelta.
        if self._total_time > 0:
            new_time = int((percent / 100.0) * self._total_time)
            self.time_changed.emit(new_time, self._total_time)

    def preview_seek_time(self, percent):
        """Aggiorna solo il display del tempo (usato durante il drag
        della progress bar quando il player sta suonando). Non effettua
        il salto finche' l'utente non rilascia la pallina."""
        percent = max(0, min(100, percent))
        if self._total_time > 0:
            new_time = int((percent / 100.0) * self._total_time)
            self.time_changed.emit(new_time, self._total_time)

    def pause_midi(self):
        # Se il player non sta girando, non ha senso: evita di mettere
        # la UI in uno stato "paused" senza un player reale.
        if self.player and self.player.isRunning():
            if self.player.is_paused:
                self.player.resume()
                self.state_changed.emit("playing")
            else:
                self.player.pause()
                self.state_changed.emit("paused")

    def stop_midi(self):
        if not self.player:
            self.playback_finished()
            return

        if hasattr(self, '_tick_timer') and self._tick_timer is not None:
            self._tick_timer.stop()

        if self.player.isRunning():
            self.player.stop()
        else:
            self.playback_finished()

    def _on_time_changed(self, current, total):
        """Memorizza il totale per non perderlo a fine riproduzione."""
        if total and total > 0:
            self._total_time = total
        self.time_changed.emit(current, total)

    def playback_finished(self):
        sender = self.sender()
        if sender is not None and self.player is not None and sender is not self.player:
            return
        if hasattr(self, '_tick_timer') and self._tick_timer is not None:
            self._tick_timer.stop()
        # Mantieni il tempo totale anche a fine brano: 0:00 / 3:45
        self.time_changed.emit(0, self._total_time)
        # Riporta la pallina della progress bar all'inizio
        self.midi_progress.emit(0)
        if self.pdf_viewer:
            self.pdf_viewer.hide_midi_progress()
        self.playback_finished_signal.emit()
        if self.current_midi:
            self.state_changed.emit("ready")
        else:
            self.state_changed.emit("empty")

    def clear(self):
        if hasattr(self, '_tick_timer') and self._tick_timer is not None:
            self._tick_timer.stop()

        player = self.player
        self.player = None
        if player is not None:
            for sig, slot in (
                (player.note_event, self.on_note_event),
                (player.note_event_timed, self.on_note_event_timed),
                (player.total_notes, self.on_total_notes),
                (player.time_changed, self._on_time_changed),
                (player.finished, self.playback_finished),
            ):
                try:
                    sig.disconnect(slot)
                except (TypeError, RuntimeError):
                    pass

            if player.isRunning():
                player.stop()

        self.current_midi = None
        self._total_time = 0
        self._pending_seek_percent = None
        self.time_changed.emit(0, 0)
        self.state_changed.emit("empty")

    def set_volume(self, value):
        self._current_volume = value
        if self.player:
            self.player.set_volume(value)

    def set_speed(self, multiplier):
        self._current_speed = multiplier
        if self.player:
            self.player.set_speed(multiplier)

    def set_count_in(self, beats):
        self._count_in_beats = max(0, int(beats))
        if self.player and self.player.isRunning():
            self.player.set_count_in(self._count_in_beats)
