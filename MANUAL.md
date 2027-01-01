# GalileVi Manual

**Version 1.1.7** — GNU LilyPond Editor for Classical Guitar

---

## 1. Introduction

GalileVi is an advanced music editor for **GNU LilyPond**, designed for
classical guitar. It integrates into a single application:

- Text editor with GNU LilyPond syntax highlighting
- Compilation with real-time feedback
- PDF viewer with **Point & Click** (click on a note and jump to the code)
- MIDI player synchronized with the PDF
- **Bar-sequencer** that follows playback on the staff
- Wizard for creating new multi-part scores
- Quick Insert for fingerings, strings, barres, dynamics, etc.

---

## 2. Requirements

- **GNU LilyPond** >= 2.24 (from lilypond.org)
- **Python 3.10+** with PyQt6, PyMuPDF, mido
- **FluidSynth** (optional, for MIDI)
- Linux (Arch/Manjaro, Debian/Ubuntu/Mint)

---

## 3. Getting Started

### 3.1 New empty file
`Ctrl+N` — creates a file with the basic structure.

### 3.2 New from Wizard
`Ctrl+Shift+N` — opens the assisted configuration wizard:
- **Titles and Headers**: dedication, title, composer, etc.
- **Parts and Voices**: instrument selection (Strings, Winds, Keyboard, Voices, Other)
- **Score Settings**: key, time, note language, MIDI

### 3.3 Open a file
`Ctrl+O` — the dialog shows a sidebar with **Home**, **USB**, **tmp**.

### 3.4 Compile
`Ctrl+M` — starts GNU LilyPond compilation.

---

## 4. Interface

- **Toolbar** at the top
- **QuickDock "Quick Insert"** on the left (187px)
- **MIDI panel** in the upper center
- **Editor** in the center
- **GNU LilyPond Messages** in the lower center
- **PDF** on the right

You can hide/show each panel from the **View** menu.

---

## 5. Text Editor

### 5.1 Syntax highlighting
GNU LilyPond with color highlighting.

### 5.2 Auto-indent on Enter
Pressing `Enter` after `{` indents by +1; before `}` by -1.

### 5.3 Auto-newline after `|`
After typing `|`, if no other text arrives within 250ms, it wraps to a new line.

### 5.4 Line numbers
Visible in the left margin.

### 5.5 Block folding
Click the arrow to open/close `{}` blocks.

### 5.6 Bracket matching
Highlights the corresponding bracket.

### 5.7 Autocompletion
`Ctrl+Space` completes include files or GNU LilyPond commands.

### 5.8 Editor shortcuts
- `Ctrl+D` — Duplicate note/selection
- `Ctrl+K` — Comment/uncomment
- `Ctrl+Shift+R` — Wrap in repeat volta 2
- `Ctrl+Shift+I` — Reindent whole file

---

## 6. Compilation

### 6.1 Compile
`Ctrl+M` — lightning icon in the toolbar.

### 6.2 GNU LilyPond version selection
**Edit → Settings → GNU LilyPond**
- **Executable**: path to the binary
- **Detect versions**: searches /usr/bin, ~/bin, /opt

Default: lilypond

**WARNING**: GNU LilyPond 2.26.0 has a glissando regression.
Use 2.24.4 until 2.26.1.

---

## 7. PDF Viewer

- **Zoom**: minus/plus buttons or Ctrl+wheel
- **Facing pages**: Ctrl+Shift+A
- **Open externally**: arrow button
- **Export PDF**: export button
- **Print**: print button

---

## 8. Point & Click

### 8.1 Left click on a note
Moves the cursor in the editor.

### 8.2 Shift+Click
Selects the range from A to B.

### 8.3 Click on a text word
Jumps to the definition in the .ly file.

### 8.4 Right click on a note
Context menu:
- **Move to voice...**
- **Move (replace) to voice...**
- **Move and merge to voice...**
- **Move to staff above/below** (multi-staff)
- **Move/Copy from selection to voice → note 1st, 2nd, ..., Nth**
  (extract a single pitch from multiple `<...>` chords)

If there is a **multi-item selection** in the editor (>= 2 notes or rests),
the standard "Move to voice..." / "Copy to voice..." entries act on
**all** selected notes and rests, not just the clicked one.
The label shows `- N selected` for confirmation.

### 8.5 Move fingering
Right-clicking a note that has a fingering shows **Sposta dito** in the context menu, with up, down, right and left entries.
Each choice moves the fingering number or letter by 0.1 and writes a cumulative extra-offset tweak before the fingering in the source. Repeating the choice adds to the offset.
It works with left-hand numeric fingerings and right-hand letter fingerings. If the note has no fingering, the entry does not appear.
Known limitation: in very dense chords, a fingering already moved a lot can cover the neighbouring number and intercept the right click. In that case click the note head or reduce the existing offset.

### 8.6 Disable
Button in the toolbar.

---

## 9. Bar-sequencer

`Ctrl+B` — toggles the bar that follows playback.

- **Blue** = active
- **Gray** = disabled

Known limitation: not perfectly synchronized on tempo/rhythm changes.

---

## 10. MIDI

- **Playback**: play, pause/stop and `seek` with active tempo calculation at the target position
- **Volume**: left slider
- **Speed**: right slider
- **Count-in (`Count:`)**: selector (`Off`, `2`, `3`, `4` beats) to add a lead-in count on MIDI channel 9 (`note 76` on beat 1, `note 77` on subsequent beats), scaled by speed and volume and persisted in `QSettings`
- **Repeat**: toolbar toggle button to enable or disable repeats

---

## 11. Quick Insert

Left panel with collapsible sections:

### 11.1 Left Hand / Right Hand
Numeric fingerings (0-4).

### 11.2 Continuous / Single string
- **Continuous string**: applies the string across the note
- **Single string**: applies the string before the note

### 11.3 Barre
- **String** (1/6..6/6)
- **Fret** (I-VIII)

### 11.4 Remove
- **Remove string**
- **Remove barre**
- **Remove all**

### 11.5 Other sections
Dynamics, Extended markings, Ornaments, Tempos/Meters, Keys/Clefs,
Text/Markup, Repeats/Signs, Articulations, Timbre, Utility, Include,
Structure, Trill/Ornaments.

---

## 12. New Score Wizard

`Ctrl+Shift+N` — opens the multi-part wizard.

### 12.1 Parts and Voices Tab
- Categories: Strings, Winds, Keyboard, Voices, Other
- Add/remove/reorder parts
- Guitar voices 1-4, piano RH/LH voices 1-4

### 12.2 Note language
13 languages available: english, italiano, nederlands, deutsch,
francais, espanol, portugues, catalan, norsk, suomi, vlaams, svenska.

Notes in `key` and `relative` are automatically translated.

---

## 13. Move / Copy Note

Right click on a note or rest in the PDF for the context menu.

### 13.1 Move to voice (move)
If the beat is free: moves. If conflict: message, no change.

### 13.2 Move (replace)
If conflict: replaces the existing note.

### 13.3 Move and merge
If conflict: creates a chord.

### 13.4 Move to staff above/below
For multi-staff files.

### 13.5 Multi-selection (bulk)
With a **selection of several notes and rests** in the editor:
- the context menu offers the standard "Move to voice..." /
  "Copy to voice..." entries in bulk mode (label `- N selected`);
- ALL selected notes and rests are moved/copied, in correct
  temporal order;
- if a destination is already occupied, the bulk skips the note and
  counts the failure (it does not overwrite existing notes);
- items are processed in descending beat order (tail edits do not
  shift the timestamps of earlier items).

### 13.6 Rests (`r4`, `R1*4`, `r8.`)
Rests can be moved or copied just like notes. The original rest
duration is preserved (including multi-measure rests `R...*N`).

### 13.7 Voices with `\repeat volta N { ... }`
If the destination beat falls **at the end of or beyond** the
`\repeat`, the note/rest is inserted **after the closing `}`**
with measure-aligned compensating rests. The repeat is NOT extended.
If the beat falls **inside** the repeat, the note goes inside it.

### 13.8 Octave handling
The system preserves the absolute octave of the source note.

### 13.9 Undo
`Ctrl+Z` undoes everything in one go.

---

## 13bis. Startup and single-instance

GalileVi supports **one process per user**:

- opening a `.ly` file from Dolphin/Files while GalileVi is already
  open: the file opens as a **new tab** in the existing window;
- `galilevi file.ly` from a terminal opens the file (if the app is
  closed) or adds it as a tab (if it is open);
- double-click on a `.ly` file from the file manager: opens GalileVi
  or forwards the file to the existing instance.

Mechanism: `QLocalServer`/`QLocalSocket` on socket `galilevi-<user>`
in the system socket directory. If the server does not respond, the
second instance becomes primary.

---

## 14. Themes and settings

### 14.1 Theme
GalileVi includes 4 themes: Dark, Light, Monokai, Solarized.

### 14.2 Editor colors
You can customize the 8 syntax highlighting colors.

### 14.3 Font
You can change the font used by the editor.

## 15. Transposition

GalileVi includes an advanced transposition engine that understands `\relative` and multiple voices.

1. Select text, or place the cursor inside a voice.
2. **Edit → Transpose...** (or `Ctrl+Shift+Y`).
3. Choose the scope:
   - **Selection**: only the selected text.
   - **Current voice**: the voice where the cursor is located.
   - **All voices**: transposes every voice in the file (respecting their `\relative`).
   - **Whole file**: like "All voices", but also transposes `\key` commands.
4. Choose the interval type:
   - **Semitones** or **Tones**: chromatic transposition.
   - **Diatonic**: shifts the notes by a musical interval (2nd, 3rd, 4th, ...).
     With diatonic, a second dropdown lets you pick the **quality**:
     - **Major** / **Minor** (for 2nd, 3rd, 6th, 7th)
     - **Perfect** (for 4th, 5th, 8th)
     - **Diminished** / **Augmented** (for all intervals)
     
     Example: E + major 3rd = G#, E + minor 3rd = G, E + diminished 3rd = Gb,
     E + augmented 3rd = G##. The accidental is computed automatically.
5. Click **Transpose**.

**Note**: transposition is "smart": if you move a note into a voice with a different `\relative`, GalileVi automatically recalculates the octave marks (`'` and `,`) so the note sounds at the correct octave.

## 16. Keyboard shortcuts

### File
| Command | Shortcut |
|---|---|
| New | `Ctrl+N` |
| New from Wizard | `Ctrl+Shift+N` |
| Open | `Ctrl+O` |
| Open from current file folder | `Ctrl+Shift+O` |
| Save | `Ctrl+S` |
| Save as | `Ctrl+Shift+S` |
| Close tab | `Ctrl+W` |
| Quit | `Ctrl+Q` |

### Edit
| Command | Shortcut |
|---|---|
| Undo | `Ctrl+Z` |
| Redo | `Ctrl+Y` |
| Cut | `Ctrl+X` |
| Copy | `Ctrl+C` |
| Paste | `Ctrl+V` |
| Duplicate note/selection | `Ctrl+D` |
| Duplicate measure | `Ctrl+Shift+B` |
| Transpose... | `Ctrl+Shift+Y` |
| Comment | `Ctrl+K` |
| Enclose in... (menu) | `Ctrl+Shift+R` |
| Insert tuplet 3/2 | `Ctrl+3` |
| Insert custom tuplet | `Ctrl+Shift+T` |
| Reindent file | `Ctrl+Shift+I` |
| Go to matching bracket | `Ctrl+Shift+M` |
| Find | `Ctrl+F` |
| Find next | `F3` |
| Find previous | `Shift+F3` |
| Settings | `Ctrl+Alt+S` |

### Compile
| Command | Shortcut |
|---|---|
| Compile | `Ctrl+M` |
| Update with convert-ly | `Ctrl+Shift+C` |

### View
| Command | Shortcut |
|---|---|
| Bar-sequencer (on/off) | `Ctrl+B` |
| Toggle QuickDock | `Ctrl+I` |
| Side-by-side pages | `Ctrl+Shift+A` |
| Zoom in | `Ctrl++` |
| Zoom out | `Ctrl+-` |
| PDF magnifier | `Ctrl+L` |
| Next PDF page | `PageDown` |
| Previous PDF page | `PageUp` |

### Editor
| Command | Shortcut |
|---|---|
| Autocomplete include/MIDI instrument | `Ctrl+Space` |
| Confirm autocomplete | `Enter` / `Tab` |
| Close autocomplete popup | `Esc` |
| Go to matching bracket | `Ctrl+Shift+M` |

### Help
| Command | Shortcut |
|---|---|
| User manual | `F1` |
| Keyboard shortcuts | `Ctrl+/` |
| GNU LilyPond documentation | `F9` |

---

## What's new in version 1.1.7

- **Commenting with Ctrl+K**: with an active selection, Ctrl+K comments only the selected text as a `%{ ... %}` block; for a partial selection, a direction immediately before it (`^\`, `_\`, `-\`) is included in the comment. Whole-line selections use `%` at the start of each line. With no selection, Ctrl+K comments from the cursor to the end of the line.
- **One line, one bar**: an Edit command for the selection or the whole document; it is also applied automatically to voices touched by Move/Copy, inserting missing bar checks and normalising spacing before `|`.
- **Duplicate note/selection from the PDF**: the PDF context menu inserts the copy right after the original, keeping duration, fingerings, articulations and ties, and recalculating octave marks.
- **Markup commands**: Edit and the PDF context menu merge two adjacent markups into a `\left-column` in reverse order, or swap two adjacent markups and the two `\line` entries of an already merged column.
- **Word clicks in multi-file projects**: a title or text clicked in the book PDF opens the source file for the clicked page and position, even with identical titles and several tabs open.
- **Keyboard shortcuts**: Help → Keyboard shortcuts (`Ctrl+/`) shows the up-to-date shortcut list, with search.
- **PDF navigation**: more readable page selector; `PageDown` and `PageUp` move by a whole page.
- **Panel sizes**: compiling no longer shrinks Quick Insert or the PDF viewer; the GNU LilyPond Messages terminal height is preserved.
- **More readable fingerings**: larger fingering and string numbers, including continuous string numbers.
- **Fixes**: Ctrl+Z correctly undoes Ctrl+D; the lower inline-note panel no longer merges neighbouring lines and preserves octaves outside the edited line.
- **About GalileVi**: description broadened to all instruments and ensembles, updated Features page.

---

## 17. Troubleshooting

### Compilation failed
Check the GNU LilyPond path in Settings and the `gui.ly` folder.

### New Ctrl+N file does not compile
With GNU LilyPond 2.26 and Guile 3, templates must not call calc-custom-stroke-text, a function removed from gui.ly. Since version 1.1.6, files created with Ctrl+N compile without this error.

### PDF not updating
Make sure the `.ly` file has been saved and compiled without errors.

### MIDI truncated
This issue was resolved in recent versions. If it happens, check the `\midi` block in your file.

### Bar-sequencer inaccurate
Known limitation on files with changing tempos. Disable with `Ctrl+B`.

---

## 18. Info

- **Website**: https://github.com/oiram73/galilevi
- **Author**: Mario Moles
- **License**: GPL-3.0-or-later
- **Version**: 1.1.7-1 (27/12/2026)
