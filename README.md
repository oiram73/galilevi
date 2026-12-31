# GalileVi

GalileVi is a LilyPond editor designed with particular attention to classical guitar, but usable for all instruments and ensembles.

It combines a LilyPond-aware text editor with an integrated PDF viewer, point-and-click navigation between score and source, MIDI playback, sequencer bar, quick-insert tools, fingering tools, move/copy note operations between voices, MusicXML/MIDI import and export, and audio/video export.

## Requirements

- Python 3.10 or newer
- PyQt6
- PyMuPDF
- mido
- Pillow
- LilyPond installed and available in PATH, or configured in Settings

Optional external tools are used by some export features, including FluidSynth, ffmpeg and lytk.

## Run from source

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python main.py
```

## Documentation

- [Manuale italiano](MANUALE.md)
- [English manual](MANUAL.md)

## License

GalileVi is free software released under the GNU General Public License, version 3 or later (GPL-3.0-or-later). See [LICENSE](LICENSE).

## Support GalileVi

If GalileVi is useful to you, you can support its development through [GitHub Sponsors](https://github.com/sponsors/oiram73) or [Ko-fi](https://ko-fi.com/galilevi). Thank you!
