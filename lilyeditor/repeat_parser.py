"""Parser per estrarre la mappa di playback (audio -> visuale) da un file .ly."""

import re

def _find_main_voice(text):
    """Trova il blocco della voce principale (quella con più '|')."""
    # Trova tutte le definizioni di variabile: nome = \relative ... { ... }
    # o nome = { ... }
    pattern = re.compile(r'(\w+)\s*=\s*(\\relative\s+[a-g][\'\,]*\s*)?\{')
    best = None
    best_bars = -1
    
    for m in pattern.finditer(text):
        name = m.group(1)
        # Trova la graffa di apertura corrispondente
        start_brace = text.find('{', m.start())
        if start_brace == -1:
            continue
        
        # Trova la graffa di chiusura contando la profondità
        depth = 1
        i = start_brace + 1
        while i < len(text) and depth > 0:
            if text[i] == '{':
                depth += 1
            elif text[i] == '}':
                depth -= 1
            i += 1
        
        if depth != 0:
            continue
        
        content = text[start_brace:i]
        bars = content.count('|')
        if bars > best_bars:
            best_bars = bars
            best = (name, content)
    
    return best


def _tokenize_lily(text):
    """Tokenizza il codice GNU LilyPond in modo semplice."""
    tokens = []
    i = 0
    while i < len(text):
        c = text[i]
        if c.isspace():
            i += 1
            continue
        if c == '%':
            # Salta fino a fine riga
            while i < len(text) and text[i] != '\n':
                i += 1
            continue
        if c == '"':
            # Stringa
            i += 1
            while i < len(text) and text[i] != '"':
                if text[i] == '\\':
                    i += 2
                else:
                    i += 1
            i += 1
            continue
        if c == '\\':
            # Comando: \ + lettere
            start = i
            i += 1
            while i < len(text) and (text[i].isalpha() or text[i] == '-'):
                i += 1
            tokens.append(text[start:i])
            continue
        if c == '|':
            tokens.append('|')
            i += 1
            continue
        if c in '{}':
            tokens.append(c)
            i += 1
            continue
        if c.isalpha():
            start = i
            while i < len(text) and text[i].isalpha():
                i += 1
            tokens.append(text[start:i])
            continue
        if c.isdigit():
            start = i
            while i < len(text) and text[i].isdigit():
                i += 1
            tokens.append(text[start:i])
            continue
        # Altro carattere: salta
        i += 1
    return tokens


def _find_matching(tokens, start):
    depth = 0
    for i in range(start, len(tokens)):
        if tokens[i] == '{':
            depth += 1
        elif tokens[i] == '}':
            depth -= 1
            if depth == 0:
                return i
    return -1


class Measure:
    def __init__(self, id):
        self.id = id
    def __repr__(self): return f"M({self.id})"


class Sequence:
    def __init__(self):
        self.children = []
    def __repr__(self): return f"Seq({len(self.children)})"


class Repeat:
    def __init__(self, times):
        self.times = times
        self.body = None
    def __repr__(self): return f"Rep({self.times})"


class Alternative:
    def __init__(self):
        self.branches = []
    def __repr__(self): return f"Alt({len(self.branches)})"


def _parse(tokens, start, end, counter):
    seq = Sequence()
    i = start
    while i < end:
        t = tokens[i]
        if t == '|':
            seq.children.append(Measure(counter[0]))
            counter[0] += 1
            i += 1
        elif t == '\\repeat' and i + 2 < end and tokens[i+1] == 'volta':
            try:
                times = int(tokens[i+2])
            except ValueError:
                times = 2
            j = i + 3
            while j < end and tokens[j] != '{':
                j += 1
            if j >= end:
                i += 1
                continue
            close = _find_matching(tokens, j)
            if close == -1:
                i += 1
                continue
            rep = Repeat(times)
            rep.body = _parse(tokens, j + 1, close, counter)
            seq.children.append(rep)
            i = close + 1
        elif t == '\\alternative':
            j = i + 1
            while j < end and tokens[j] != '{':
                j += 1
            if j >= end:
                i += 1
                continue
            close = _find_matching(tokens, j)
            if close == -1:
                i += 1
                continue
            alt = Alternative()
            k = j + 1
            while k < close:
                if tokens[k] == '{':
                    bclose = _find_matching(tokens, k)
                    if bclose == -1:
                        break
                    alt.branches.append(_parse(tokens, k + 1, bclose, counter))
                    k = bclose + 1
                else:
                    k += 1
            seq.children.append(alt)
            i = close + 1
        else:
            i += 1
    return seq


def _evaluate(node):
    if isinstance(node, Measure):
        return [node.id]
    if isinstance(node, Sequence):
        result = []
        k = 0
        while k < len(node.children):
            child = node.children[k]
            if isinstance(child, Repeat):
                alt = None
                if k + 1 < len(node.children) and isinstance(node.children[k+1], Alternative):
                    alt = node.children[k+1]
                for rep_idx in range(child.times):
                    result.extend(_evaluate(child.body))
                    if alt:
                        if rep_idx < len(alt.branches) - 1:
                            result.extend(_evaluate(alt.branches[rep_idx]))
                        else:
                            result.extend(_evaluate(alt.branches[-1]))
                k += 2 if alt else 1
                continue
            result.extend(_evaluate(child))
            k += 1
        return result
    if isinstance(node, Repeat):
        result = []
        for _ in range(node.times):
            result.extend(_evaluate(node.body))
        return result
    if isinstance(node, Alternative):
        result = []
        for b in node.branches:
            result.extend(_evaluate(b))
        return result
    return []


def get_playback_map(ly_text):
    """Restituisce la lista di indici di misura audio -> visiva (0-based)."""
    main = _find_main_voice(ly_text)
    if not main:
        return []
    name, content = main
    tokens = _tokenize_lily(content)
    counter = [0]
    seq = _parse(tokens, 0, len(tokens), counter)
    return _evaluate(seq)
