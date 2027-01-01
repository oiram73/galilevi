# Manuale GalileVi

**Versione 1.1.7** — Editor GNU LilyPond per chitarra classica

---

## 1. Introduzione

GalileVi è un editor musicale avanzato per **GNU LilyPond**, progettato per la
chitarra classica. Integra in un'unica applicazione:

- Editor di testo con syntax highlighting GNU LilyPond
- Compilazione con feedback in tempo reale
- Visualizzatore PDF con **Point & Click** (clicchi sulla nota e vai al codice)
- Riproduttore MIDI sincronizzato con il PDF
- **Barra-sequencer** che segue l'esecuzione sul pentagramma
- Wizard per creare nuovi spartiti multi-parte
- Inserimento Veloce di diteggiature, corde, barré, dinamiche, etc.

---

## 2. Requisiti

- **GNU LilyPond** >= 2.24 (installabile da lilypond.org)
- **Python 3.10+** con PyQt6, PyMuPDF, mido
- **FluidSynth** (opzionale, per MIDI)
- Linux (Arch/Manjaro, Debian/Ubuntu/Mint)

---

## 3. Primi passi

### 3.1 Nuovo file vuoto
`Ctrl+N` — crea un file con la struttura base.

### 3.2 Nuovo da Wizard
`Ctrl+Shift+N` — apre il wizard di configurazione assistita:
- **Titoli e Intestazioni**: dedica, titolo, compositore, etc.
- **Parti e Voci**: scelta strumenti (Archi, Fiati, Tastiera, Voci, Altro)
- **Impostazioni spartito**: tonalità, tempo, lingua delle note, MIDI

### 3.3 Aprire un file
`Ctrl+O` — il dialogo mostra la sidebar con **Home**, **USB**, **tmp**.

### 3.4 Compilare
`Ctrl+M` — avvia la compilazione GNU LilyPond.

---

## 4. Interfaccia

- **Toolbar** in alto
- **QuickDock "Inserimento Veloce"** a sinistra (187px)
- **Pannello MIDI** al centro in alto
- **Editor** al centro
- **Messaggi GNU LilyPond** in basso al centro
- **PDF** a destra

Puoi nascondere/mostrare ogni pannello dal menu **Visualizza**.

---

## 5. Editor di testo

### 5.1 Syntax highlighting
GNU LilyPond con evidenziazione colori.

### 5.2 Auto-indent su Invio
Premendo `Invio` dopo `{` indenta di +1; prima di `}` di -1.

### 5.3 Auto-newline dopo `|`
Dopo aver digitato `|`, se non arriva altro testo in 250ms, va a capo.

### 5.4 Numeri di riga
Visibili nel margine sinistro.

### 5.5 Folding dei blocchi
Click sulla freccia per aprire/chiudere i blocchi `{}`.

### 5.6 Match delle parentesi
Evidenzia la parentesi corrispondente.

### 5.7 Autocompletamento
`Ctrl+Spazio` completa file include o comandi GNU LilyPond.

### 5.8 Scorciatoie editor
- `Ctrl+D` — Duplica nota/selezione
- `Ctrl+K` — Commenta/decommenta
- `Ctrl+Shift+R` — Racchiudi in repeat volta 2
- `Ctrl+Shift+I` — Reindenta tutto

---

## 6. Compilazione

### 6.1 Compilare
`Ctrl+M` — icona con il fulmine in toolbar.

### 6.2 Scelta versione GNU LilyPond
**Modifica → Impostazioni → GNU LilyPond**
- **Eseguibile**: path al binario
- **Rileva versioni**: cerca in /usr/bin, ~/bin, /opt

Default: lilypond

**ATTENZIONE**: GNU LilyPond 2.26.0 ha una regressione sui glissandi.
Usare 2.24.4 fino a 2.26.1.

---

## 7. Visualizzatore PDF

- **Zoom**: pulsanti meno/piu o Ctrl+rotella
- **Pagine affiancate**: Ctrl+Shift+A
- **Apri esternamente**: pulsante con la freccia
- **Esporta PDF**: pulsante di esportazione
- **Stampa**: pulsante stampa

---

## 8. Point & Click

### 8.1 Click sinistro su nota
Porta il cursore nell'editor.

### 8.2 Shift+Click
Seleziona il range da A a B.

### 8.3 Click su parola di testo
Va alla definizione nel .ly.

### 8.4 Click destro su nota
Menu contestuale:
- **Sposta a voce...**
- **Sposta (sostituisci) a voce...**
- **Sposta e unisci a voce...**
- **Sposta al rigo sopra/sotto** (multi-staff)
- **Sposta/Copia da selezione a voce → note 1a, 2a, ..., Na**
  (estrazione di una singola nota da accordi `<...>` multipli)

Se nell'editor c'è una **selezione multipla** (≥ 2 note o pause),
le voci standard "Sposta a voce..." / "Copia a voce..." agiscono su
**tutte** le note e pause della selezione, non solo su quella cliccata.
La label della voce mostra `- N selezionate` per conferma.

### 8.5 Sposta dito
Con click destro su una nota che ha una diteggiatura, il menu contestuale mostra **Sposta dito** con le voci su, giù, destra e sinistra.
Ogni scelta sposta il numero o la lettera della diteggiatura di 0.1 e scrive nel sorgente un tweak extra-offset cumulativo prima della diteggiatura. Ripetendo la scelta, lo spostamento si somma.
Funziona con diteggiature numeriche mano sinistra e lettere mano destra. Se la nota non ha diteggiatura, la voce non compare.
Limite noto: negli accordi molto densi, una diteggiatura già spostata molto può coprire il numero vicino e intercettare il click destro. In quel caso clicca la testa della nota oppure riduci lo spostamento esistente.

### 8.6 Disattivare
Pulsante in toolbar.

---

## 9. Barra-sequencer

`Ctrl+B` — attiva/disattiva la barra che segue l'esecuzione.

- **Blu** = attiva
- **Grigio** = disattiva

Limite noto: non perfettamente sincrona su cambi ritmo/tempo.

---

## 10. MIDI

- **Riproduzione**: play, pausa/stop e ricerca (`seek`) con calcolo del tempo attivo al punto selezionato
- **Volume**: slider sinistra
- **Velocità**: slider destra
- **Count-in (`Count:`)**: selettore (`Off`, `2`, `3`, `4` battiti) per inserire un conteggio preliminare su canale MIDI 9 (`nota 76` sul primo battito, `nota 77` sui successivi), scalato in base a velocità e volume e salvato in `QSettings`
- **Ripetizione (`Repeat`)**: pulsante nella barra per attivare o disattivare i ritornelli/ripetizioni

---

## 11. Inserimento Veloce

Pannello sinistro con sezioni collassabili:

### 11.1 Mano Sinistra / Destra
Diteggiature numeriche (0-4).

### 11.2 Corda continua / singola
- **Corda continua**: applica la corda su tutta la nota
- **Corda singola**: applica la corda prima della nota

### 11.3 Barre (barré)
- **Corda** (1/6..6/6)
- **Tasto** (I-VIII)

### 11.4 Rimuovi
- **Rimuovi corda**
- **Rimuovi barre**
- **Rimuovi tutto**

### 11.5 Altre sezioni
Dinamiche, Indicazioni estese, Abbellimenti, Tempi/Metri, Tonalità/Chiavi,
Testo/Markup, Ripetizioni/Segni, Articolazioni, Timbro, Utility, Include,
Struttura, Trillo/Ornamenti.

---

## 12. Wizard nuovo spartito

`Ctrl+Shift+N` — apre il wizard multi-parte.

### 12.1 Tab Parti e Voci
- Categorie: Archi, Fiati, Tastiera, Voci, Altro
- Aggiungi/togli/riordina parti
- Voci chitarra 1-4, voci piano RH/LH 1-4

### 12.2 Lingua delle note
13 lingue disponibili: english, italiano, nederlands, deutsch,
francais, espanol, portugues, catalan, norsk, suomi, vlaams, svenska.

Le note in `key` e `relative` sono tradotte automaticamente.

---

## 13. Sposta / Copia nota

Click destro su una nota o pausa nel PDF per il menu contestuale.

### 13.1 Sposta a voce (move)
Se il beat è libero: sposta. Se conflitto: messaggio, nessuna modifica.

### 13.2 Sposta (sostituisci)
Se conflitto: sostituisce la nota esistente.

### 13.3 Sposta e unisci (merge)
Se conflitto: crea un accordo.

### 13.4 Sposta al rigo sopra/sotto
Per file multi-staff.

### 13.5 Selezione multipla (bulk)
Con una **selezione di più note e pause** nell'editor:
- il menu contestuale offre le voci standard "Sposta a voce..." /
  "Copia a voce..." in modalità bulk (label `- N selezionate`);
- TUTTE le note e pause della selezione vengono spostate/copiate,
  in ordine temporale corretto;
- se una destinazione è già occupata, il bulk salta la nota e conta
  il fallimento (non sovrascrive note esistenti);
- le note/resti vengono elaborati in ordine decrescente di beat
  (le modifiche in coda non spostano i timestamp di testa).

### 13.6 Pause (`r4`, `R1*4`, `r8.`)
Anche le pause possono essere spostate o copiate come le note. Il sistema
preserva la durata della pausa sorgente (comprese pause multi-misura
`R...*N`).

### 13.7 Voci con `\repeat volta N { ... }`
Se il beat di destinazione cade **alla fine o oltre** il `\repeat`,
la nota/pausa viene inserita **dopo il `}`** del repeat, con pause di
compensazione allineate alla misura. Il repeat NON viene allungato.
Se il beat cade **dentro** il repeat, la nota entra nel repeat.

### 13.8 Gestione ottava
Il sistema mantiene l'ottava assoluta della nota sorgente.

### 13.9 Undo
`Ctrl+Z` annulla tutto in un colpo.

---

## 13bis. Avvio e single-instance

GalileVi supporta **un solo processo** per utente:

- aprendo un file `.ly` da Dolphin/Files mentre GalileVi è già aperto,
  il file si apre come **nuova scheda** nella finestra esistente;
- da terminale `galilevi file.ly` apre il file (se l'app è chiusa) o lo
  aggiunge come scheda (se è aperta);
- doppio click su un file `.ly` dal file manager: apre GalileVi o passa
  il file all'istanza esistente.

Meccanismo: `QLocalServer`/`QLocalSocket` su socket `galilevi-<utente>`
nella directory socket di sistema. Se il server non risponde, la seconda
istanza diventa primaria.

---

## 14. Temi e impostazioni

### 14.1 Tema
- **Sole / Luna** in toolbar per switch Scuro/Chiaro
- 4 temi: Scuro, Chiaro, Monokai, Solarized

### 14.2 Colori editor
8 color picker personalizzabili.

### 14.3 Font
- **Testo**: pulsante in toolbar
- **Editor**: dialog Ricerca Font

---


## 15. Trasposizione

GalileVi include un motore di trasposizione avanzato che comprende i `\relative` e le voci multiple.

1. Seleziona il testo, oppure posiziona il cursore dentro una voce.
2. Vai su **Modifica → Trasponi...** (o premi `Ctrl+Shift+Y`).
3. Scegli l'ambito:
   - **Selezione**: solo il testo evidenziato.
   - **Voce corrente**: la voce in cui si trova il cursore.
   - **Tutte le voci**: traspone ogni voce del file (rispettando i loro `\relative`).
   - **Tutto il file**: come "Tutte le voci", ma traspone anche i comandi `\key`.
4. Scegli il tipo di intervallo:
   - **Semitoni** o **Toni**: trasposizione cromatica (l'alterazione non cambia).
   - **Diatonico**: sposta le note di un intervallo musicale (2ª, 3ª, 4ª, ...).
     Con il diatonico appare una seconda tendina per scegliere la **qualità**:
     - **Maggiore** / **Minore** (per 2ª, 3ª, 6ª, 7ª)
     - **Giusta** (per 4ª, 5ª, 8ª)
     - **Diminuita** / **Aumentata** (per tutti gli intervalli)
     
     Esempio: E + 3ª maggiore = G#, E + 3ª minore = G, E + 3ª diminuita = Gb,
     E + 3ª aumentata = G##. L'alterazione viene calcolata automaticamente
     in base alla qualità scelta.
5. Clicca su **Trasponi**.

**Nota**: la trasposizione è "intelligente": se sposti una nota in una voce con un `\relative` diverso, GalileVi ricalcola automaticamente gli apici (`'`) e i pedici (`,`) per far suonare la nota all'ottava giusta, senza che tu debba fare nulla.

## 16. Scorciatoie da tastiera

### File
| Comando | Scorciatoia |
|---|---|
| Nuovo | `Ctrl+N` |
| Nuovo da Wizard | `Ctrl+Shift+N` |
| Apri | `Ctrl+O` |
| Apri dalla cartella del file attuale | `Ctrl+Shift+O` |
| Salva | `Ctrl+S` |
| Salva come | `Ctrl+Shift+S` |
| Chiudi tab | `Ctrl+W` |
| Esci | `Ctrl+Q` |

### Modifica
| Comando | Scorciatoia |
|---|---|
| Annulla | `Ctrl+Z` |
| Ripeti | `Ctrl+Y` |
| Taglia | `Ctrl+X` |
| Copia | `Ctrl+C` |
| Incolla | `Ctrl+V` |
| Duplica nota/selezione | `Ctrl+D` |
| Duplica battuta | `Ctrl+Shift+B` |
| Trasponi... | `Ctrl+Shift+Y` |
| Commenta | `Ctrl+K` |
| Racchiudi in... (menu) | `Ctrl+Shift+R` |
| Inserisci tuplet 3/2 | `Ctrl+3` |
| Inserisci tuplet personalizzato | `Ctrl+Shift+T` |
| Reindenta file | `Ctrl+Shift+I` |
| Vai a parentesi corrispondente | `Ctrl+Shift+M` |
| Cerca | `Ctrl+F` |
| Trova successivo | `F3` |
| Trova precedente | `Shift+F3` |
| Impostazioni | `Ctrl+Alt+S` |

### Compila
| Comando | Scorciatoia |
|---|---|
| Compila | `Ctrl+M` |
| Aggiorna con convert-ly | `Ctrl+Shift+C` |

### Visualizza
| Comando | Scorciatoia |
|---|---|
| Barra-sequencer (on/off) | `Ctrl+B` |
| Toggle QuickDock | `Ctrl+I` |
| Pagine affiancate | `Ctrl+Shift+A` |
| Zoom avanti | `Ctrl++` |
| Zoom indietro | `Ctrl+-` |
| Lente d'ingrandimento PDF | `Ctrl+L` |
| Pagina PDF successiva | `PagDown` |
| Pagina PDF precedente | `PagUp` |

### Editor
| Comando | Scorciatoia |
|---|---|
| Autocomplete include/strumento MIDI | `Ctrl+Spazio` |
| Conferma autocomplete | `Enter` / `Tab` |
| Chiudi popup autocomplete | `Esc` |
| Vai a parentesi corrispondente | `Ctrl+Shift+M` |

### Aiuto
| Comando | Scorciatoia |
|---|---|
| Manuale utente | `F1` |
| Comandi da tastiera | `Ctrl+/` |
| Documentazione GNU LilyPond | `F9` |

---

## Novità della versione 1.1.7

- **Commento con Ctrl+K**: con una selezione attiva, Ctrl+K commenta solo la parte selezionata come blocco `%{ ... %}`; se la selezione è parziale, un'eventuale direzione immediatamente precedente (`^\`, `_\`, `-\`) viene inclusa nel commento. Se la selezione copre righe intere, viene usato `%` a inizio riga. Senza selezione, Ctrl+K commenta dal cursore a fine riga.
- **Una riga, una battuta**: comando in Modifica per selezione o intero documento; viene applicato anche in automatico alle voci toccate da Sposta/Copia, inserendo i bar check mancanti e normalizzando gli spazi prima di `|`.
- **Duplica nota/selezione dal PDF**: dal menu contestuale sul PDF inserisce la copia subito dopo l'originale, mantenendo durata, diteggiature, articolazioni e legatura, con ricalcolo dei segni di ottava.
- **Comandi markup**: Modifica e menu contestuale PDF uniscono due markup adiacenti in una `\left-column` invertendone l'ordine, oppure invertono due markup adiacenti e le due `\line` di una colonna già unita.
- **Click su parole in file multipli**: il titolo o testo cliccato nel PDF-libro apre il file sorgente della pagina e posizione cliccate, anche con titoli uguali e più schede aperte.
- **Comandi da tastiera**: Aiuto → Comandi da tastiera (`Ctrl+/`) mostra la lista aggiornata delle scorciatoie, con ricerca.
- **Navigazione PDF**: selettore pagina più leggibile; `PagDown` e `PagUp` spostano di una pagina intera.
- **Dimensioni pannelli**: compilare non riduce più Inserimento veloce né il lettore PDF; l'altezza del terminale Messaggi GNU LilyPond viene mantenuta.
- **Diteggiature più leggibili**: numeri di dito e di corda ingranditi, anche per i numeri di corda continui.
- **Correzioni**: Ctrl+Z annulla correttamente un Ctrl+D; il pannello inferiore di modifica nota non fonde più le righe vicine e preserva le ottave fuori dalla riga modificata.
- **A proposito di GalileVi**: descrizione ampliata a tutti gli strumenti ed ensemble, scheda Caratteristiche aggiornata.

---

## 17. Risoluzione problemi

### Compilazione fallita
- Controlla il pannello **Messaggi GNU LilyPond**
- Il file compila da terminale?

### Nuovo file Ctrl+N non compila
Con GNU LilyPond 2.26 e Guile 3, i template non devono richiamare calc-custom-stroke-text, funzione rimossa da gui.ly. Dalla versione 1.1.6 i file creati con Ctrl+N compilano senza questo errore.

### PDF non si aggiorna
- Ctrl+M per ricompilare
- Verifica cartella inclusioni

### MIDI troncato
Bug noto (32 note invece di 42). Compila prima di riprodurre.

### Barra-sequencer poco precisa
Limite noto su file con cambi di ritmo. Disattivabile con Ctrl+B.

---

## 18. Info

- **Sito**: https://github.com/oiram73/galilevi
- **Autore**: Mario Moles
- **Licenza**: GPL-3.0-or-later
- **Versione**: 1.1.7-1 (27/12/2026)
