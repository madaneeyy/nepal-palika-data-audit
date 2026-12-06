"""Name normalisation and type detection shared by all parsers.

Nepali place names appear in many spellings across sources (Kabhrepalanchok /
Kavrepalanchok, Dhanusa / Dhanusha, "X Rural Municipality" / "X Gaunpalika" / "X (RM)").
These helpers turn them into comparable keys. They are deliberately conservative:
matching decisions are made later (Day 3) and always within the same district.
"""

import re
import unicodedata
from difflib import SequenceMatcher

# Order matters: the longer Nepali suffixes contain the shorter ones.
NEPALI_TYPE_SUFFIXES = [
    ("उपमहानगरपालिका", "sub_metropolitan_city"),
    ("महानगरपालिका", "metropolitan_city"),
    ("गाउँपालिका", "rural_municipality"),
    ("गाउपालिका", "rural_municipality"),  # common spelling without chandrabindu
    ("नगरपालिका", "municipality"),
]

# Order matters here too ("sub-metropolitan" contains "metropolitan"). NSO spells it "Metropolitian".
ENGLISH_TYPE_PATTERNS = [
    (r"sub[\s-]*metropolit(?:i)?an|upamahanagarpalika", "sub_metropolitan_city"),
    (r"metropolit(?:i)?an|mahanagarpalika", "metropolitan_city"),
    (r"rural\s+municipality|gaunpalika|gaupalika|gaon\s*palika", "rural_municipality"),
    (r"municipality|nagarpalika", "municipality"),
]

# Words removed when building a palika name key.
TYPE_WORDS = re.compile(
    r"\b(sub[\s-]*metropolit(?:i)?an|metropolit(?:i)?an|rural|municipality|municipal|city|gaunpalika|gaupalika|"
    r"nagarpalika|upamahanagarpalika|mahanagarpalika|rm|district|province)\b",
    re.I,
)

# Spelling variants seen in Nepali transliteration; applied after lower-casing and
# removing spaces/punctuation. Kept small and explicit.
SPELLING = [
    ("ow", "o"),
    ("bh", "b"), ("kh", "k"), ("gh", "g"), ("chh", "ch"), ("th", "t"), ("dh", "d"), ("ph", "p"), ("f", "p"),
    ("aa", "a"), ("ee", "i"), ("oo", "u"), ("w", "v"), ("sh", "s"), ("z", "j"),
    ("v", "b"),  # b/v are interchangeable in romanised Nepali (Kavre / Kabhre)
]


def strip_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def type_from_nepali(name: str | None) -> str | None:
    if not isinstance(name, str) or not name:
        return None
    for suffix, t in NEPALI_TYPE_SUFFIXES:
        if suffix in name:
            return t
    return None


def type_from_english(text: str | None) -> str | None:
    if not isinstance(text, str) or not text:
        return None
    for pattern, t in ENGLISH_TYPE_PATTERNS:
        if re.search(pattern, text, re.I):
            return t
    return None


# Devanagari variants that differ only in spelling convention: (from, to).
NEPALI_SPELLING = [
    ("ँ", "ं"),  # chandrabindu -> anusvara
    ("़", ""),  # nukta
    ("‌", ""), ("‍", ""),  # zero-width (non-)joiner
    ("ी", "ि"), ("ू", "ु"),  # long -> short i/u
    ("व", "ब"), ("श", "स"), ("ष", "स"),
]


def nepali_key(name: str | None) -> str:
    """Comparable key for a Devanagari palika name: drops the type suffix and spelling
    variants (गाउँपालिका / गाउपालिका, ी / ि, व / ब, श / ष / स)."""
    if not isinstance(name, str) or not name:
        return ""
    s = unicodedata.normalize("NFC", name)
    s = re.sub(r"\(.*?\)", " ", s).split(",")[0]
    s = re.sub(r"गाउँ\s+पालिका|नगर\s+पालिका", "पालिका", s)
    for suffix, _ in NEPALI_TYPE_SUFFIXES:
        s = s.replace(suffix, " ")
    s = s.replace("पालिका", " ").replace("जिल्ला", " ")
    for a, b in NEPALI_SPELLING:
        s = s.replace(a, b)
    return re.sub(r"[^ऀ-ॿ]|[।-९]", "", s)  # Devanagari letters only, no digits/danda


_CONSONANTS = dict(zip(
    "कखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसह",
    "k kh g gh ng ch chh j jh n t th d dh n t th d dh n p ph b bh m y r l w sh sh s h".split(),
    strict=True,
))
_VOWELS = dict(zip("अआइईउऊऋएऐओऔ", "a aa i i u u ri e ai o au".split(), strict=True))
_MATRAS = dict(zip("ािीुूृेैोौ", "aa i i u u ri e ai o au".split(), strict=True))
_VIRAMA, _NASALS = "्", "ँं"


def romanize(text: str | None) -> str:
    """Rough Devanagari -> Latin transliteration, only good enough to feed name_key() for
    fuzzy matching (विजयनगर -> bijayanagar, नार्फु -> naarphu). Keeps the inherent 'a'
    except at the end of a word."""
    if not isinstance(text, str):
        return ""
    s = unicodedata.normalize("NFC", text).replace("़", "")
    out: list[str] = []
    for i, ch in enumerate(s):
        nxt = s[i + 1] if i + 1 < len(s) else ""
        if ch in _CONSONANTS:
            out.append(_CONSONANTS[ch])
            if nxt not in _MATRAS and nxt != _VIRAMA and nxt in _CONSONANTS.keys() | set(_NASALS):
                out.append("a")
        elif ch in _MATRAS:
            out.append(_MATRAS[ch])
        elif ch in _VOWELS:
            out.append(_VOWELS[ch])
        elif ch in _NASALS:
            out.append("n")
        elif ch == _VIRAMA:
            continue
        else:
            out.append(ch)
    return "".join(out)


def roman_key(name: str | None) -> str:
    """name_key() of a romanised Devanagari name, type suffix removed first."""
    if not isinstance(name, str) or not name:
        return ""
    s = re.sub(r"\(.*?\)", " ", unicodedata.normalize("NFC", name)).split(",")[0]
    for suffix, _ in NEPALI_TYPE_SUFFIXES:
        s = s.replace(suffix, " ")
    return name_key(romanize(s))


def name_key(name: str | None) -> str:
    """Comparable key for a palika or district name: drops type words, disambiguators
    such as ', Siraha' or '(RM)', punctuation, and common transliteration variants."""
    if not isinstance(name, str) or not name:
        return ""
    s = strip_accents(name).lower()
    s = re.sub(r"\(.*?\)", " ", s)  # "(RM)", "(Nepal)"
    s = s.split(",")[0]  # "Bhagwanpur, Siraha" -> "Bhagwanpur"
    s = TYPE_WORDS.sub(" ", s)
    s = re.sub(r"[^a-z]", "", s)
    for a, b in SPELLING:
        s = s.replace(a, b)
    return re.sub(r"(.)\1+", r"\1", s)  # collapse doubled letters


def name_similarity(a: str, b: str) -> float:
    """Similarity of two name keys; one being a prefix of the other counts as 0.9."""
    if not a or not b:
        return 0.0
    short, long_ = sorted((a, b), key=len)
    if len(short) >= 4 and long_.startswith(short):
        return 0.9
    return SequenceMatcher(None, a, b).ratio()
