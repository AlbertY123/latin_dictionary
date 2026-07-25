"""Parse William Whitaker's public-domain data files into lookup indices.

Three source files are used (all public domain, from the WORDS program):

  DICTLINE.GEN  ~39,000 dictionary entries.  Each line is:
                  stem1(19) stem2(19) stem3(19) stem4(19) POS <codes> <5 flags> meaning
                Stems are indexed 1..4 and correspond to the "stem key" that an
                inflection attaches to (noun: 1=nom stem, 2=oblique; verb:
                1/2=present, 3=perfect, 4=supine; adj: 1/2=positive, 3=comp, 4=super).

  INFLECTS.LAT  ~1,800 inflectional endings.  Each ending records its POS, its
                declension/conjugation + variant, the grammatical features it
                expresses, the stem key it attaches to, its length, and the
                ending string itself.

  UNIQUES.LAT   irregular fully-formed words (sum, eo, ...) as 3-line records.

The public interface is `load()` which returns a `Lexicon` holding:
  * lexemes       list[Lexeme]
  * stem_index    dict: normalised stem string -> list[(lexeme_index, stem_key)]
  * inflect_index dict: normalised ending string -> list[Inflection]
  * uniques       dict: normalised form -> list[Unique]
"""

from __future__ import annotations

import os
import unicodedata
from dataclasses import dataclass, field

# --------------------------------------------------------------------------- #
# Normalisation.  Classical Latin did not distinguish i/j or u/v.  Whitaker's
# stems mix the conventions, so we fold both the dictionary keys and the user's
# query onto a single canonical alphabet before comparing.
# --------------------------------------------------------------------------- #

def normalize(s: str) -> str:
    # Lower-case, strip diacritics (macrons/breves that learners type: ā ē ō...),
    # fold the classical i/j and u/v spellings together, and drop anything that
    # is not a letter (stray punctuation, digits, spaces).
    s = unicodedata.normalize("NFD", s.strip().lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.replace("j", "i").replace("v", "u")
    return "".join(c for c in s if c.isalpha())


# --------------------------------------------------------------------------- #
# Data locations.
# --------------------------------------------------------------------------- #

_HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get(
    "WHITAKER_DATA",
    os.path.join(_HERE, os.pardir, "whitakers-words"),
)


def _data_path(name: str) -> str:
    return os.path.join(DATA_DIR, name)


# --------------------------------------------------------------------------- #
# Records.
# --------------------------------------------------------------------------- #

@dataclass
class Lexeme:
    pos: str                 # N, V, ADJ, ADV, PREP, PRON, NUM, CONJ, INTERJ ...
    stems: list              # 4 entries; None where absent
    decl: str                # declension / conjugation number (as string)
    variant: str
    extra: dict              # gender, kind, comparison, case, etc. (POS specific)
    flags: list              # 5 single-char flags: age, area, geo, freq, source
    meaning: str


@dataclass
class Inflection:
    pos: str
    decl: str
    variant: str
    key: int                 # which stem (1..4) this ending attaches to
    ending: str              # normalised ending string ('' for zero endings)
    feats: dict              # grammatical features (case/number/gender/tense...)
    age: str
    freq: str


@dataclass
class Unique:
    form: str
    pos: str
    decl: str
    variant: str
    feats: dict
    meaning: str


@dataclass
class Prefix:
    text: str
    connect: str          # required first letter of the remaining stem ('' = any)
    from_pos: str         # POS the prefix attaches to ('X' = any)
    to_pos: str
    meaning: str


@dataclass
class Suffix:
    text: str
    from_pos: str         # base word's part of speech
    from_decl: str
    to_pos: str           # derived word's part of speech ...
    to_decl: str          # ... and its inflection class
    to_variant: str
    key: int              # which stem of the base word the suffix attaches to
    meaning: str


@dataclass
class Tackon:
    text: str
    pos: str              # POS the tackon may follow ('X' = any)
    meaning: str


# Irregular high-frequency lexemes that WORDS injects in program code rather
# than storing in DICTLINE.  The copula "sum, esse, fui, futurus" is the only
# core verb genuinely absent from the data files; it needs an empty 2nd stem so
# that  ""+"est" = "est",  ""+"esse" = "esse",  etc.  (Its endings live in the
# conjugation-5 section of INFLECTS and are matched by the normal engine.)
_SUPPLEMENTS = [
    Lexeme(
        pos="V", stems=["s", "", "fu", "fut"],
        decl="5", variant="1", extra={"kind": "TO_BE"},
        flags=list("XXXAX"),
        meaning="be; exist; (auxiliary verb); happen, take place; be located;",
    ),
]


@dataclass
class Lexicon:
    lexemes: list = field(default_factory=list)
    stem_index: dict = field(default_factory=dict)
    inflect_index: dict = field(default_factory=dict)
    uniques: dict = field(default_factory=dict)
    prefixes: list = field(default_factory=list)
    suffixes: list = field(default_factory=list)
    tackons: list = field(default_factory=list)


# --------------------------------------------------------------------------- #
# DICTLINE parsing.
# --------------------------------------------------------------------------- #

# How many code tokens follow the POS token, and what they mean.
_DICT_CODES = {
    "N":      ["decl", "variant", "gender", "kind"],
    "ADJ":    ["decl", "variant", "comparison"],
    "V":      ["decl", "variant", "kind"],
    "VPAR":   ["decl", "variant", "kind"],
    "ADV":    ["comparison"],
    "PREP":   ["case"],
    "PRON":   ["decl", "variant", "kind"],
    "PACK":   ["decl", "variant", "kind"],
    "NUM":    ["decl", "variant", "kind", "value"],
    "SUPINE": ["decl", "variant", "kind"],
    "CONJ":   [],
    "INTERJ": [],
    "TACKON": [],
    "PREFIX": [],
    "SUFFIX": [],
    "X":      [],
}


def _parse_dictline(line: str):
    raw_stems = [line[0:19], line[19:38], line[38:57], line[57:76]]
    stems = []
    for s in raw_stems:
        s = s.strip()
        stems.append(None if s in ("", "zzz") else s)

    rest = line[76:].rstrip("\n")
    tokens = rest.split()
    if not tokens:
        return None
    pos = tokens[0]
    code_names = _DICT_CODES.get(pos)
    if code_names is None:
        # Unknown POS: fall back to zero code tokens.
        code_names = []

    n = len(code_names)
    codes = tokens[1:1 + n]
    flags = tokens[1 + n:1 + n + 5]
    meaning = " ".join(tokens[1 + n + 5:]).strip()

    if len(codes) < n or len(flags) < 5:
        return None  # malformed line, skip

    extra = dict(zip(code_names, codes))
    decl = extra.pop("decl", "0")
    variant = extra.pop("variant", "0")

    return Lexeme(
        pos=pos,
        stems=stems,
        decl=decl,
        variant=variant,
        extra=extra,
        flags=flags,
        meaning=meaning,
    )


# --------------------------------------------------------------------------- #
# INFLECTS parsing.
# --------------------------------------------------------------------------- #

# (has_decl_variant, [feature names between decl/var and the stem key])
_INFL_SCHEMA = {
    "N":      (True,  ["case", "number", "gender"]),
    "ADJ":    (True,  ["case", "number", "gender", "comparison"]),
    "NUM":    (True,  ["case", "number", "gender", "numtype"]),
    "PRON":   (True,  ["case", "number", "gender"]),
    "V":      (True,  ["tense", "voice", "mood", "person", "number"]),
    "VPAR":   (True,  ["case", "number", "gender", "tense", "voice", "ppl"]),
    "SUPINE": (True,  ["case", "number", "gender"]),
    "ADV":    (False, ["comparison"]),
    "PREP":   (False, ["case"]),
    "CONJ":   (False, []),
    "INTERJ": (False, []),
}


def _parse_inflect(line: str):
    # Strip trailing comment.
    if "--" in line:
        line = line[:line.index("--")]
    tokens = line.split()
    if len(tokens) < 4:
        return None
    pos = tokens[0]
    schema = _INFL_SCHEMA.get(pos)
    if schema is None:
        return None
    has_dv, feat_names = schema

    i = 1
    if has_dv:
        decl, variant = tokens[i], tokens[i + 1]
        i += 2
    else:
        decl, variant = "0", "0"

    feats = {}
    for name in feat_names:
        if i >= len(tokens):
            return None
        feats[name] = tokens[i]
        i += 1

    # key, ending-length, [ending], age, freq
    try:
        key = int(tokens[i])
        endlen = int(tokens[i + 1])
    except (ValueError, IndexError):
        return None
    i += 2

    if endlen > 0:
        if i >= len(tokens):
            return None
        ending = tokens[i]
        i += 1
    else:
        ending = ""

    age = tokens[i] if i < len(tokens) else "X"
    freq = tokens[i + 1] if i + 1 < len(tokens) else "X"

    return Inflection(
        pos=pos,
        decl=decl,
        variant=variant,
        key=key,
        ending=normalize(ending),
        feats=feats,
        age=age,
        freq=freq,
    )


# --------------------------------------------------------------------------- #
# UNIQUES parsing (3-line records).
# --------------------------------------------------------------------------- #

def _parse_uniques(lines):
    out = []
    i = 0
    n = len(lines)
    while i < n:
        form = lines[i].rstrip("\n")
        if not form.strip() or form.lstrip().startswith("--"):
            i += 1
            continue
        if i + 2 >= n:
            break
        info = lines[i + 1]
        meaning = lines[i + 2].rstrip("\n").strip()
        tokens = info.split()
        pos = tokens[0] if tokens else "X"
        feats = {}
        decl = variant = "0"
        # Best-effort feature capture for display; matching is by exact form.
        if pos in ("V", "VPAR") and len(tokens) >= 8:
            decl, variant = tokens[1], tokens[2]
            for name, tok in zip(
                ["tense", "voice", "mood", "person", "number"], tokens[3:8]
            ):
                feats[name] = tok
        elif pos in ("N", "ADJ", "PRON", "NUM") and len(tokens) >= 6:
            decl, variant = tokens[1], tokens[2]
            for name, tok in zip(["case", "number", "gender"], tokens[3:6]):
                feats[name] = tok
        out.append(
            Unique(
                form=form.strip(),
                pos=pos,
                decl=decl,
                variant=variant,
                feats=feats,
                meaning=meaning,
            )
        )
        i += 3
    return out


# --------------------------------------------------------------------------- #
# ADDONS parsing (prefixes, suffixes, tackons) -- 3-line records.
# --------------------------------------------------------------------------- #

def _parse_addons(lines):
    prefixes, suffixes, tackons = [], [], []
    i, n = 0, len(lines)
    while i < n:
        head = lines[i].rstrip("\n")
        kind = head.split(None, 1)[0] if head.strip() else ""
        if kind not in ("PREFIX", "SUFFIX", "TACKON") or i + 2 >= n:
            i += 1
            continue
        l1 = head.split()
        l2 = lines[i + 1].split()
        meaning = lines[i + 2].rstrip("\n").strip()

        if kind == "PREFIX":
            text = normalize(l1[1]) if len(l1) > 1 else ""
            connect = normalize(l1[2]) if len(l1) > 2 else ""
            from_pos = l2[0] if l2 else "X"
            to_pos = l2[1] if len(l2) > 1 else from_pos
            if text:
                prefixes.append(Prefix(text, connect, from_pos, to_pos, meaning))

        elif kind == "SUFFIX":
            text = normalize(l1[1]) if len(l1) > 1 else ""
            from_pos = l2[0] if l2 else "X"
            from_decl = l2[1] if len(l2) > 1 else "0"
            to_pos = l2[2] if len(l2) > 2 else "X"
            to_decl = l2[3] if len(l2) > 3 else "0"
            to_variant = l2[4] if len(l2) > 4 else "0"
            try:
                key = int(l2[-1])
            except (ValueError, IndexError):
                key = 0
            if text:
                suffixes.append(Suffix(text, from_pos, from_decl, to_pos,
                                       to_decl, to_variant, key, meaning))

        elif kind == "TACKON":
            text = normalize(l1[1]) if len(l1) > 1 else ""
            pos = l2[0] if l2 else "X"
            if text:
                tackons.append(Tackon(text, pos, meaning))

        i += 3
    # Longer affixes first so the most specific match wins.
    prefixes.sort(key=lambda p: -len(p.text))
    suffixes.sort(key=lambda s: -len(s.text))
    tackons.sort(key=lambda t: -len(t.text))
    return prefixes, suffixes, tackons


# --------------------------------------------------------------------------- #
# Loader.
# --------------------------------------------------------------------------- #

def load(data_dir: str | None = None) -> Lexicon:
    global DATA_DIR
    if data_dir:
        DATA_DIR = data_dir

    lex = Lexicon()

    # DICTLINE ------------------------------------------------------------- #
    with open(_data_path("DICTLINE.GEN"), "r", encoding="latin-1") as f:
        for line in f:
            entry = _parse_dictline(line)
            if entry is None:
                continue
            idx = len(lex.lexemes)
            lex.lexemes.append(entry)
            for key in range(1, 5):
                stem = entry.stems[key - 1]
                if stem:
                    lex.stem_index.setdefault(normalize(stem), []).append((idx, key))

    # Supplemental irregulars (index empty-string stems too, e.g. the copula) -
    for entry in _SUPPLEMENTS:
        idx = len(lex.lexemes)
        lex.lexemes.append(entry)
        for key in range(1, 5):
            stem = entry.stems[key - 1]
            if stem is not None:
                lex.stem_index.setdefault(normalize(stem), []).append((idx, key))

    # INFLECTS ------------------------------------------------------------- #
    with open(_data_path("INFLECTS.LAT"), "r", encoding="latin-1") as f:
        for line in f:
            infl = _parse_inflect(line)
            if infl is None:
                continue
            lex.inflect_index.setdefault(infl.ending, []).append(infl)

    # UNIQUES -------------------------------------------------------------- #
    with open(_data_path("UNIQUES.LAT"), "r", encoding="latin-1") as f:
        for u in _parse_uniques(f.readlines()):
            lex.uniques.setdefault(normalize(u.form), []).append(u)

    # ADDONS --------------------------------------------------------------- #
    with open(_data_path("ADDONS.LAT"), "r", encoding="latin-1") as f:
        lex.prefixes, lex.suffixes, lex.tackons = _parse_addons(f.readlines())

    return lex


if __name__ == "__main__":
    import time

    t0 = time.time()
    lx = load()
    dt = time.time() - t0
    print(f"loaded in {dt:.2f}s")
    print(f"  lexemes         : {len(lx.lexemes):,}")
    print(f"  stem index keys : {len(lx.stem_index):,}")
    print(f"  inflection keys : {len(lx.inflect_index):,}")
    print(f"  unique forms    : {len(lx.uniques):,}")
    print(f"  prefixes        : {len(lx.prefixes):,}")
    print(f"  suffixes        : {len(lx.suffixes):,}")
    print(f"  tackons         : {len(lx.tackons):,}")
