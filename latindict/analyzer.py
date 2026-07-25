"""Morphological analysis: turn any inflected Latin word into dictionary entries.

The algorithm mirrors Whitaker's WORDS:

  1.  Look the whole (normalised) word up in the UNIQUES table of irregulars.
  2.  Split the word into every possible  stem + ending  pair.  For each pair,
      an ending that exists in the inflection table is matched against every
      dictionary stem equal to the pair's stem.  A match requires:
          * compatible part of speech,
          * matching declension/conjugation (0 = wildcard),
          * matching variant (0 = wildcard),
          * the ending's stem-key equals the dictionary stem's position (1..4).
  3.  Enclitics (-que, -ne, -ve) are stripped and the remainder re-analysed.

Results are grouped by dictionary entry so each headword is shown once with all
the grammatical forms that produced it.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from . import labels
from .data import Inflection, Lexeme, Lexicon, load, normalize

# Which dictionary POS an inflection's POS is allowed to attach to.
_POS_ACCEPT = {
    "N": {"N"},
    "ADJ": {"ADJ"},
    "V": {"V"},
    "VPAR": {"V"},
    "SUPINE": {"V"},
    "ADV": {"ADV"},
    "PREP": {"PREP"},
    "PRON": {"PRON", "PACK"},
    "NUM": {"NUM"},
    "CONJ": {"CONJ"},
    "INTERJ": {"INTERJ"},
}

_ENCLITICS = [("que", "and (enclitic)"), ("ne", "(enclitic question particle)"),
              ("ve", "or (enclitic)")]

# Longest ending in the table (used to bound the split search).
_MAX_ENDING = 7


def _num_match(a: str, b: str) -> bool:
    return a == "0" or b == "0" or a == b


def _clean_affix(meaning: str) -> str:
    """Tidy an ADDONS meaning for display (drop the '-' stem placeholders)."""
    m = meaning.strip()
    # Keep only the first sense group; affix glosses pile up alternatives.
    m = m.split(";")[0]
    m = m.replace("--", " ").replace(" - ", " ").strip()
    m = m.strip("-").strip()
    return m or meaning.strip()


def _compatible(infl: Inflection, lex: Lexeme, stem_key: int) -> bool:
    if infl.key != stem_key:
        return False
    if lex.pos not in _POS_ACCEPT.get(infl.pos, {infl.pos}):
        return False
    if not _num_match(infl.decl, lex.decl):
        return False
    if not _num_match(infl.variant, lex.variant):
        return False
    # Adverb degree (positive/comparative/superlative).  All three adverb
    # endings attach to the same stem, so the degree can only come from the
    # entry's own comparison code; a degree-specific ending must match that code
    # exactly.  (Adjectives don't need this: their degrees live on different
    # stems, which the stem-key check already separates.  The general "ADV X"
    # endings carry comparison X and are matched purely by stem position.)
    if infl.pos == "ADV":
        inf_comp = infl.feats.get("comparison", "X")
        if inf_comp != "X" and lex.extra.get("comparison", "X") != inf_comp:
            return False
    return True


@dataclass
class Parse:
    """One grammatical interpretation of the entered form."""
    infl_pos: str
    feats: dict
    description: str
    ending: str
    age: str
    freq: str


@dataclass
class Result:
    """A dictionary entry plus every way the query mapped onto it."""
    lex: Lexeme
    parses: list = field(default_factory=list)
    enclitic: str | None = None
    is_unique: bool = False
    # Word-formation (only set for results assembled from prefixes/suffixes/
    # tackons when the word is not found directly).
    prefix_text: str = ""      # prepended to each principal part of the headword
    tackon_text: str = ""      # appended to each principal part of the headword
    head_override: str = ""    # explicit headword (used by suffix derivations)
    formation: str = ""        # human-readable note describing the formation


class Analyzer:
    def __init__(self, lexicon: Lexicon | None = None):
        self.lx = lexicon or load()
        self.all_infls = [i for lst in self.lx.inflect_index.values() for i in lst]
        self.max_ending = max((len(k) for k in self.lx.inflect_index), default=7)
        self._english = None            # built lazily on first English search

    def search_english(self, query: str, limit: int = 60):
        """Return dictionary Lexemes whose English meaning matches `query`."""
        if self._english is None:
            from .english import EnglishIndex
            self._english = EnglishIndex(self.lx)
        return [self.lx.lexemes[i] for i in self._english.search(query, limit)]

    # ------------------------------------------------------------------ #
    # Paradigm generation (for reconstructing dictionary headwords).
    # ------------------------------------------------------------------ #

    def build_form(self, lex: Lexeme, wanted: dict, infl_pos: str | None = None):
        """Return the inflected form of `lex` matching feature dict `wanted`,
        e.g. {"case": "NOM", "number": "S"}.  None if it can't be built."""
        best = None
        best_rank = None
        for infl in self.all_infls:
            if infl_pos and infl.pos != infl_pos:
                continue
            if lex.pos not in _POS_ACCEPT.get(infl.pos, {infl.pos}):
                continue
            if not _num_match(infl.decl, lex.decl):
                continue
            if not _num_match(infl.variant, lex.variant):
                continue
            if any(infl.feats.get(k) != v for k, v in wanted.items()):
                continue
            stem = lex.stems[infl.key - 1] if 1 <= infl.key <= 4 else None
            if stem is None:      # "" is a real (empty) stem, e.g. the copula
                continue
            # Prefer the most standard ending: age X (all periods), freq A.
            rank = ("ABCDEFX".find(infl.freq or "X"),
                    infl.variant != lex.variant)
            if best_rank is None or rank < best_rank:
                best_rank = rank
                best = stem + infl.ending
        return best

    # ------------------------------------------------------------------ #
    # Core lookup.
    # ------------------------------------------------------------------ #

    def _raw_matches(self, word: str):
        """Yield (lexeme_index, Parse) for a single normalised word."""
        seen = set()
        w = word
        n = len(w)
        # Try every split into stem + ending.
        for cut in range(max(0, n - self.max_ending), n + 1):
            stem, ending = w[:cut], w[cut:]
            infls = self.lx.inflect_index.get(ending)
            if not infls:
                continue
            stem_entries = self.lx.stem_index.get(stem)
            if not stem_entries:
                continue
            for lex_idx, stem_key in stem_entries:
                lex = self.lx.lexemes[lex_idx]
                for infl in infls:
                    if not _compatible(infl, lex, stem_key):
                        continue
                    desc = labels.describe_parse(infl.pos, infl.feats)
                    dedup = (lex_idx, ending, tuple(sorted(infl.feats.items())))
                    if dedup in seen:
                        continue
                    seen.add(dedup)
                    yield lex_idx, Parse(
                        infl_pos=infl.pos,
                        feats=infl.feats,
                        description=desc,
                        ending=ending,
                        age=infl.age,
                        freq=infl.freq,
                    )

    # ------------------------------------------------------------------ #
    # Public API.
    # ------------------------------------------------------------------ #

    def _base(self, form: str, enclitic: str | None = None):
        """Direct results for one form: irregular whole-words + inflection.
        No word-formation, so it is safe to call from the formation engine."""
        by_lex = {}
        order = []

        for u in self.lx.uniques.get(form, []):
            key = ("U", form, id(u))
            if key not in by_lex:
                lex = Lexeme(
                    pos=u.pos, stems=[u.form, None, None, None],
                    decl=u.decl, variant=u.variant, extra={},
                    flags=list("XXXXX"), meaning=u.meaning,
                )
                r = Result(lex=lex, enclitic=enclitic, is_unique=True)
                r.parses.append(Parse(
                    infl_pos=u.pos, feats=u.feats,
                    description=labels.describe_parse(u.pos, u.feats),
                    ending="", age="X", freq="X",
                ))
                by_lex[key] = r
                order.append(key)

        for lex_idx, parse in self._raw_matches(form):
            if lex_idx not in by_lex:
                r = Result(lex=self.lx.lexemes[lex_idx], enclitic=enclitic)
                by_lex[lex_idx] = r
                order.append(lex_idx)
            by_lex[lex_idx].parses.append(parse)

        return [by_lex[k] for k in order if by_lex[k].parses]

    def analyze(self, query: str):
        w = normalize(query)
        if not w:
            return []

        # Direct analysis: the whole word, then with an enclitic removed.
        results = list(self._base(w))
        for suffix, note in _ENCLITICS:
            if w.endswith(suffix) and len(w) > len(suffix):
                for r in self._base(w[: -len(suffix)], enclitic=f"-{suffix}: {note}"):
                    results.append(r)

        # Fall back to word-formation only when nothing was found directly
        # (mirrors Whitaker: constructed forms are a last resort).
        if not results:
            results = self._formation(w)

        results.sort(key=self._rank)
        return results

    # ------------------------------------------------------------------ #
    # Word formation (prefix / suffix / tackon) -- fallback only.
    # ------------------------------------------------------------------ #

    def _formation(self, w: str):
        out = []
        out += self._prefix_formation(w)
        out += self._tackon_formation(w)
        out += self._suffix_formation(w)
        # De-duplicate by displayed headword + parse set.
        seen = set()
        uniq = []
        for r in out:
            key = (r.head_override, r.prefix_text, r.tackon_text, r.lex.meaning,
                   tuple(p.description for p in r.parses))
            if key in seen:
                continue
            seen.add(key)
            uniq.append(r)
        return uniq

    def _prefix_formation(self, w: str):
        out = []
        for p in self.lx.prefixes:
            t = p.text
            if len(w) <= len(t) or not w.startswith(t):
                continue
            rem = w[len(t):]
            if p.connect and not rem.startswith(p.connect):
                continue
            for r in self._base(rem):
                if p.from_pos not in ("X", r.lex.pos):
                    continue
                r.prefix_text = t
                r.formation = f"prefix {t}- ({_clean_affix(p.meaning)})"
                out.append(r)
        return out

    def _tackon_formation(self, w: str):
        out = []
        for tk in self.lx.tackons:
            t = tk.text
            if len(w) <= len(t) or not w.endswith(t):
                continue
            rem = w[: -len(t)]
            for r in self._base(rem):
                if tk.pos not in ("X", r.lex.pos):
                    continue
                r.tackon_text = t
                r.formation = f"tackon -{t} ({_clean_affix(tk.meaning)})"
                out.append(r)
        return out

    def _suffix_formation(self, w: str):
        """Derivational suffixes, e.g. -tas (noun from adjective).  The derived
        word is inflected as its own part of speech, so we peel the inflection
        first, then the suffix, then look the remaining base stem up."""
        out = []
        n = len(w)
        for cut in range(max(0, n - self.max_ending), n + 1):
            der_stem, ending = w[:cut], w[cut:]
            infls = self.lx.inflect_index.get(ending)
            if not infls:
                continue
            for suf in self.lx.suffixes:
                S = suf.text
                if len(der_stem) <= len(S) or not der_stem.endswith(S):
                    continue
                base_stem = der_stem[: -len(S)]
                base_entries = self.lx.stem_index.get(base_stem)
                if not base_entries:
                    continue
                # An ending that inflects the derived (to-) part of speech.
                match_infl = None
                for infl in infls:
                    if suf.to_pos not in _POS_ACCEPT.get(infl.pos, {infl.pos}):
                        continue
                    if not _num_match(infl.decl, suf.to_decl):
                        continue
                    if not _num_match(infl.variant, suf.to_variant):
                        continue
                    match_infl = infl
                    break
                if match_infl is None:
                    continue
                for lex_idx, key in base_entries:
                    lex = self.lx.lexemes[lex_idx]
                    if suf.from_pos not in ("X", lex.pos):
                        continue
                    if suf.key and suf.key != key:
                        continue
                    head = self._derived_citation(
                        suf.to_pos, suf.to_decl, suf.to_variant, der_stem)
                    r = Result(lex=lex)
                    r.head_override = head
                    r.lex = Lexeme(
                        pos=suf.to_pos, stems=[der_stem, der_stem, None, None],
                        decl=suf.to_decl, variant=suf.to_variant, extra={},
                        flags=list("XXXXX"), meaning=lex.meaning,
                    )
                    base_cite = self._derived_citation(
                        lex.pos, lex.decl, lex.variant, base_stem) or base_stem
                    r.formation = (f"suffix -{S} ({_clean_affix(suf.meaning)}) "
                                   f"on {base_cite}")
                    r.parses.append(Parse(
                        infl_pos=match_infl.pos, feats=match_infl.feats,
                        description=labels.describe_parse(
                            match_infl.pos, match_infl.feats),
                        ending=ending, age=match_infl.age, freq=match_infl.freq,
                    ))
                    out.append(r)
        return out

    def _derived_citation(self, pos, decl, variant, stem):
        """Build a nominative-singular (and, for nouns, genitive) citation form
        for a stem of a given inflection class."""
        def find(wanted):
            for infl in self.all_infls:
                if pos not in _POS_ACCEPT.get(infl.pos, {infl.pos}):
                    continue
                if not _num_match(infl.decl, decl):
                    continue
                if not _num_match(infl.variant, variant):
                    continue
                if any(infl.feats.get(k) != v for k, v in wanted.items()):
                    continue
                return stem + infl.ending
            return None

        nom = find({"case": "NOM", "number": "S"})
        if pos == "N":
            gen = find({"case": "GEN", "number": "S"})
            if nom and gen and gen != nom:
                return f"{nom}, {gen}"
        return nom or stem

    @staticmethod
    def _rank(r: Result):
        # Prefer commoner words (freq flag A best), more parses, base form first.
        freq_flag = r.lex.flags[3] if len(r.lex.flags) > 3 else "X"
        freq_rank = "ABCDEFGHIJKX".find(freq_flag)
        if freq_rank < 0:
            freq_rank = 11
        return (0 if r.enclitic is None else 1, freq_rank, -len(r.parses))


# --------------------------------------------------------------------------- #
# Convenience module-level singleton.
# --------------------------------------------------------------------------- #

_default = None


def get_analyzer() -> Analyzer:
    global _default
    if _default is None:
        _default = Analyzer()
    return _default


def analyze(query: str):
    return get_analyzer().analyze(query)
