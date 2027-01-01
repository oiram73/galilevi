"""Mapping lingua -> canonico per le note GNU LilyPond.

Il canonico interno e': lettera [a-g] + alterazione in
{eses, es, '', is, isis}.  Esempi:
    c        = Do naturale
    cis      = Do diesis
    ces      = Do bemolle
    cisis    = Do doppio diesis
    ceses    = Do doppio bemolle
    b        = Si naturale
    bes      = Si bemolle

REGOLA: il canonico NON ha ambiguita' di lingua.  La conversione
avviene solo ai bordi (input: token raw del lexer; output: canonico).
"""
import re

_PC = {"c": 0, "d": 2, "e": 4, "f": 5, "g": 7, "a": 9, "b": 11}


# ---------------------------------------------------------------------
# Costruzione tabelle
# ---------------------------------------------------------------------
def _gen(bases, accs, overrides=None):
    """bases: list of (local_base_str, canon_letter)
       accs:  list of (local_acc_str, canon_acc_str)
    Ritorna dict: local_token -> (canon_letter, canon_acc)."""
    t = {}
    for lb, cl in bases:
        for la, ca in accs:
            t[lb + la] = (cl, ca)
    if overrides:
        t.update(overrides)
    return t


# --- English: s = sharp, f = flat, ss/ff = doppi ---
_EN_BASES = [("c", "c"), ("d", "d"), ("e", "e"), ("f", "f"),
             ("g", "g"), ("a", "a"), ("b", "b")]
_EN_ACCS = [("", ""), ("s", "is"), ("f", "es"),
            ("ss", "isis"), ("ff", "eses")]

# --- Nederlands / Deutsch / Norsk / Suomi: is = sharp, es = flat ---
_DE_BASES = [("c", "c"), ("d", "d"), ("e", "e"), ("f", "f"),
             ("g", "g"), ("a", "a"), ("h", "b"), ("b", "b")]
_DE_ACCS = [("", ""), ("is", "is"), ("es", "es"),
            ("isis", "isis"), ("eses", "eses")]

# Forma corta con 's' invece di 'es' (as = aes = La bemolle)
_SHORT_A = {"as": ("a", "es")}
# Nederlands: b = Sib, es = Mib (alias speciali)
_NL_OVR = {"b": ("b", "es"), "es": ("e", "es"), "as": ("a", "es")}
# Deutsch: b = Sib (h = Si naturale, gia' gestito dalla base)
_DE_OVR = {"b": ("b", "es"), "es": ("e", "es"), "as": ("a", "es")}

# --- Svenska: iss = sharp, ess = flat ---
_SV_ACCS = [("", ""), ("iss", "is"), ("ess", "es"),
            ("ississ", "isis"), ("essess", "eses")]
_SV_OVR = {"b": ("b", "es"), "as": ("a", "es")}

# --- Italiano / Francais / Catalan / Espanol / Portugues / Vlaams ---
_IT_BASES = [("do", "c"), ("re", "d"), ("mi", "e"), ("fa", "f"),
             ("sol", "g"), ("la", "a"), ("si", "b")]
# Italiano/francese/catalano: d = sharp, b = flat
_IT_DB_ACCS = [("", ""), ("d", "is"), ("b", "es"),
               ("dd", "isis"), ("bb", "eses")]
# Spagnolo/portoghese: s = sharp, b = flat
_ES_SB_ACCS = [("", ""), ("s", "is"), ("b", "es"),
               ("ss", "isis"), ("bb", "eses")]
# Fiammingo: k = sharp, b = flat
_VL_KB_ACCS = [("", ""), ("k", "is"), ("b", "es"),
               ("kk", "isis"), ("bb", "eses")]

_FR_BASES = [("do", "c"), ("ré", "d"), ("re", "d"), ("mi", "e"),
             ("fa", "f"), ("sol", "g"), ("la", "a"), ("si", "b")]
_PT_BASES = [("do", "c"), ("ré", "d"), ("re", "d"), ("mi", "e"),
             ("fá", "f"), ("fa", "f"), ("sol", "g"), ("lá", "a"),
             ("la", "a"), ("si", "b")]


_TABLE_BY_LANG = {
    "english":    _gen(_EN_BASES, _EN_ACCS),
    "nederlands": _gen(_DE_BASES, _DE_ACCS, _NL_OVR),
    "deutsch":    _gen(_DE_BASES, _DE_ACCS, _DE_OVR),
    "norsk":      _gen(_DE_BASES, _DE_ACCS, _DE_OVR),
    "suomi":      _gen(_DE_BASES, _DE_ACCS, _DE_OVR),
    "svenska":    _gen(_DE_BASES, _SV_ACCS, _SV_OVR),
    "italiano":   _gen(_IT_BASES, _IT_DB_ACCS),
    "français":   _gen(_FR_BASES, _IT_DB_ACCS),
    "catalan":    _gen(_IT_BASES, _IT_DB_ACCS),
    "español":    _gen(_IT_BASES, _ES_SB_ACCS),
    "espanol":    _gen(_IT_BASES, _ES_SB_ACCS),
    "português":  _gen(_PT_BASES, _ES_SB_ACCS),
    "vlaams":     _gen(_IT_BASES, _VL_KB_ACCS),
}


def _get_table(lang):
    return _TABLE_BY_LANG.get(lang, _TABLE_BY_LANG["english"])


# ---------------------------------------------------------------------
# API
# ---------------------------------------------------------------------
def get_file_language(text):
    """Legge `\\language "..."` dal testo. Default GNU LilyPond: nederlands."""
    m = re.search(r'\\language\s+"([^"]+)"', text)
    if not m:
        return "nederlands"
    lang = m.group(1).strip().lower()
    if lang in _TABLE_BY_LANG:
        return lang
    return "nederlands"


def to_canonical(token, lang="english"):
    """Token raw (es. 'do', 'cs', 'h', 'bes') -> (canon_letter,
    canon_acc, marks) oppure None se non riconosciuto.
    canon_letter in [a-g]; canon_acc in {eses, es, '', is, isis};
    marks = stringa di ' o ,."""
    if not token:
        return None

    # Separa i marks
    i = len(token)
    while i > 0 and token[i - 1] in "',":
        i -= 1
    core = token[:i]
    marks = token[i:]
    if not core:
        return None

    table = _get_table(lang)
    pair = table.get(core)
    if pair is None:
        return None
    return (pair[0], pair[1], marks)


def pitch_class_of(token, lang="english"):
    """PC (0-11) di una nota in qualunque lingua."""
    canon = to_canonical(token, lang)
    if canon is None:
        return 0
    base, acc, _ = canon
    pc = _PC[base]
    pc += {"isis": 2, "is": 1, "": 0, "es": -1, "eses": -2}[acc]
    return pc % 12


def note_token_re(lang="english"):
    """Regex (stringa) che matcha un token nota (base + alterazione).
    Non include i marks ' , (li cattura il chiamante a parte)."""
    table = _get_table(lang)
    keys = sorted(table.keys(), key=lambda x: (-len(x), x))
    return "(?:" + "|".join(re.escape(k) for k in keys) + ")"


def canonical_token_str(canon_letter, canon_acc, marks=""):
    """Ricomponi un token canonico."""
    return canon_letter + (canon_acc or "") + (marks or "")
