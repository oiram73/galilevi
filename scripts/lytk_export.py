#!/usr/bin/env python3
r"""Esporta un file .ly in MusicXML usando lytk.

Uso:
    python lytk_export.py input.ly output.musicxml [--instrument "Piano"]

Post-processing:
- sostituisce <part-name> con --instrument (o con il basename del file)
- aggiunge <offset> ai <direction placement="above"> che non ne hanno,
  per staccare i testi (markup accordi) dagli slur
- rimuove part-name vuoti
"""
import sys
import os
import re
import lytk


def extract_instrument_name_from_ly(ly_path):
    """Cerca instrumentName nel .ly (string o markup semplice)."""
    try:
        with open(ly_path, "r", encoding="utf-8", errors="replace") as f:
            text = f.read()
    except OSError:
        return None

    # instrumentName = "Pianoforte"
    m = re.search(r'instrumentName\s*=\s*"([^"]+)"', text)
    if m:
        return m.group(1)

    # instrumentName = \markup { "Pianoforte" } o { \italic "Piano" }
    m = re.search(r'instrumentName\s*=\s*\\markup\s*\{([^}]*)\}', text)
    if m:
        # Estrai solo i caratteri alfabetici/spazi dalle stringhe
        inner = m.group(1)
        # Prendi il contenuto delle stringhe tra apici
        parts = re.findall(r'"([^"]+)"', inner)
        if parts:
            return " ".join(parts).strip()
        # Fallback: rimuovi comandi LaTeX-ish, tieni parole
        plain = re.sub(r'\\[a-zA-Z]+', '', inner)
        plain = re.sub(r'[{}\\]', '', plain).strip()
        if plain:
            return plain

    # \set Staff.instrumentName = "Pianoforte"
    m = re.search(r'\\set\s+Staff\.instrumentName\s*=\s*"([^"]+)"', text)
    if m:
        return m.group(1)

    return None


def add_offsets_to_directions(xml):
    """Aggiunge <offset> ai <direction placement="above"> senza offset,
    per staccare i testi dagli slur (default MuseScore = 0, troppo vicino)."""
    # Un <offset> di 4-6 staff spaces e' un buon default per i testi sopra
    # il rigo. In MusicXML l'unita' di offset e' 1/10 di staff space? No:
    # e' in "divisions" (gia' espanso). Uso un piccolo offset in "tenths"
    # standard, che e' 1/10 di staff-space: 40 = 4 staff spaces.
    # Ma per essere sicuri, uso "sound" senza e un offset su <direction>.
    def repl(match):
        block = match.group(0)
        if '<offset' in block:
            return block
        # Inserisci <offset> subito dopo </direction-type> e <sound> se ci sono
        if '</direction-type>' in block:
            block = block.replace('</direction-type>',
                                  '</direction-type><offset>40</offset>', 1)
            return block
        return block
    return re.sub(r'<direction[^>]*>.*?</direction>', repl, xml, flags=re.DOTALL)


def relocate_words_directions(xml_str):
    """Sposta i <direction> con <words> all'inizio della misura
    (prima della prima nota), nel flusso della voce 1 (rigo superiore).
    Cosi' MuseScore li attacca alla prima nota della mano destra, non
    all'ultima del basso."""
    import xml.etree.ElementTree as ET
    try:
        root = ET.fromstring(xml_str)
    except ET.ParseError:
        return xml_str

    for part in root.findall('.//part'):
        for measure in part.findall('measure'):
            words_dirs = [c for c in list(measure)
                          if c.tag == 'direction'
                          and c.find('direction-type/words') is not None]
            if not words_dirs:
                continue
            # Rimuovi i direction dalla loro posizione attuale
            for d in words_dirs:
                measure.remove(d)
                # Forza staff=1 (o inseriscilo se manca)
                st = d.find('staff')
                if st is None:
                    st = ET.SubElement(d, 'staff')
                st.text = '1'
            # Trova indice di inserimento: prima della PRIMA nota voice=1
            insert_idx = None
            for i, c in enumerate(list(measure)):
                if c.tag == 'note':
                    v = c.findtext('voice')
                    if v == '1' or v is None:
                        insert_idx = i
                        break
            if insert_idx is None:
                # Fallback: prima della prima nota in assoluto
                for i, c in enumerate(list(measure)):
                    if c.tag == 'note':
                        insert_idx = i
                        break
            if insert_idx is None:
                insert_idx = len(list(measure))
            # Inserisci i direction in quell'indice
            for i, d in enumerate(words_dirs):
                measure.insert(insert_idx + i, d)

    return ET.tostring(root, encoding='unicode')


def convert_words_to_harmony(xml_str):
    """Converti i <direction><words> in <harmony> con kind text=custom.
    MuseScore tratta <harmony> come accordi e li mette SEMPRE sopra il
    rigo, indipendentemente dalla voce in cui appaiono."""
    import xml.etree.ElementTree as ET
    try:
        root = ET.fromstring(xml_str)
    except ET.ParseError:
        return xml_str

    def _convert(measure):
        for direction in list(measure):
            if direction.tag != 'direction':
                continue
            dt = direction.find('direction-type')
            if dt is None:
                continue
            words = dt.find('words')
            if words is None:
                continue
            text = (words.text or '').strip()
            if not text:
                continue
            # Rimuovi il direction
            measure.remove(direction)
            # Crea <harmony>
            h = ET.Element('harmony')
            h.set('placement', 'above')
            kind = ET.SubElement(h, 'kind')
            kind.set('text', text)
            kind.set('font-weight', 'bold')
            kind.text = 'none'
            staff = ET.SubElement(h, 'staff')
            staff.text = '1'
            # Inserisci al posto del direction (stessa posizione)
            # Trova indice del direction originale per reinserire
            # Semplice: appendi all'inizio della misura, dopo <attributes>
            insert_idx = 0
            for i, c in enumerate(list(measure)):
                if c.tag == 'attributes':
                    insert_idx = i + 1
                elif c.tag in ('note', 'backup', 'forward', 'harmony'):
                    break
            measure.insert(insert_idx, h)

    for part in root.findall('.//part'):
        for measure in part.findall('measure'):
            _convert(measure)

    return ET.tostring(root, encoding='unicode')


def main():
    args = sys.argv[1:]
    if len(args) < 2:
        print("Uso: lytk_export.py INPUT.ly OUTPUT.musicxml [--instrument NAME]", file=sys.stderr)
        sys.exit(1)

    input_path, output_path = args[0], args[1]
    instrument = None
    if "--instrument" in args:
        idx = args.index("--instrument")
        if idx + 1 < len(args):
            instrument = args[idx + 1]

    if not os.path.isfile(input_path):
        print(f"File non trovato: {input_path}", file=sys.stderr)
        sys.exit(1)

    # Estrai instrumentName dal .ly se non specificato
    if instrument is None:
        instrument = extract_instrument_name_from_ly(input_path)
    if instrument is None:
        instrument = os.path.splitext(os.path.basename(input_path))[0]

    try:
        score = lytk.from_lilypond(input_path)
    except Exception as e:
        print(f"Errore lytk.from_lilypond: {e}", file=sys.stderr)
        sys.exit(2)

    try:
        xml = lytk.to_musicxml(score)
    except Exception as e:
        print(f"Errore lytk.to_musicxml: {e}", file=sys.stderr)
        sys.exit(3)

    if isinstance(xml, bytes):
        xml = xml.decode("utf-8")

    # Post-processing 1: part-name sensato (escape XML)
    def xml_escape(s):
        return (s.replace("&", "&amp;").replace("<", "&lt;")
                 .replace(">", "&gt;").replace('"', "&quot;"))

    safe_instrument = xml_escape(instrument)
    xml = re.sub(r"<part-name>.*?</part-name>",
                 f"<part-name>{safe_instrument}</part-name>",
                 xml, count=1)

    # Post-processing 2: alza i markup degli accordi per non farli
    # sovrapporre agli slur (default-y 30 -> 55 = +2.5 staff spaces)
    import re as _re
    def _raise_default_y(match):
        old_val = int(match.group(1))
        if 20 <= old_val <= 40:
            return f'default-y="{old_val + 25}"'
        return match.group(0)
    xml = _re.sub(r'default-y="(\d+)"', _raise_default_y, xml)

    # Post-processing 3: forza i markup testuali (sigle accordi) sul rigo 1
    # (mano destra) anche se nel .ly sono scritti nella voce del basso.
    def _force_staff_1(match):
        block = match.group(0)
        # Solo se contiene <words> e non ha gia' <staff>
        if '<words' in block and '<staff>' not in block:
            # Inserisci <staff>1</staff> subito dopo </direction-type>
            block = block.replace('</direction-type>',
                                  '</direction-type><staff>1</staff>', 1)
        return block
    xml = _re.sub(r'<direction[^>]*>.*?</direction>', _force_staff_1,
                  xml, flags=_re.DOTALL)

    # Post-processing 4: sposta fisicamente i <direction> con <words>
    # nel flusso della voce 1 (rigo superiore)
    xml = relocate_words_directions(xml)

    # Post-processing 5: converti <direction><words> in <harmony>
    # (MuseScore mette gli accordi sempre sopra il rigo)
    xml = convert_words_to_harmony(xml)

    with open(output_path, "w", encoding="utf-8") as f:
        f.write(xml)

    print(f"OK: {output_path} ({len(xml)} byte)")
    print(f"    instrument: {instrument}")


if __name__ == "__main__":
    main()
