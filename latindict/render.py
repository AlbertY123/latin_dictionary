"""Turn analyzer Results into dictionary-style entries (dict + plain text)."""

from __future__ import annotations

import re

from . import labels
from .analyzer import Analyzer, Result
from .data import Lexeme, normalize

_CASE_NAME = {"GEN": "genitive", "DAT": "dative",
              "ABL": "ablative", "ACC": "accusative"}

# Grammatical case-government hints that Whitaker bakes into the meaning text,
# e.g. "w/DAT", "with GEN", "(w/ABL)", "+ACC".  We lift these out into pills.
_CASE_RE = re.compile(r"\(?\s*(?:w/\s*|with\s+|\+\s*)(GEN|DAT|ABL|ACC)\b\.?\s*\)?")


def _extract_cases(meaning: str):
    """Return (cleaned_meaning, [case names]) pulling case-government hints out
    of the definition so they can be shown as pills instead."""
    cases = []

    def repl(m):
        c = m.group(1)
        if c not in cases:
            cases.append(c)
        return " "

    cleaned = _CASE_RE.sub(repl, meaning)
    cleaned = re.sub(r"\(\s*\)", " ", cleaned)          # empty parens
    cleaned = re.sub(r"\s+", " ", cleaned)
    cleaned = re.sub(r"\s*;\s*(?:;\s*)+", "; ", cleaned)  # collapsed separators
    cleaned = cleaned.strip().rstrip(";, ").strip()
    if cleaned and not cleaned.endswith("."):
        cleaned += ";"
    return (cleaned or meaning.strip()), [_CASE_NAME[c] for c in cases]


def _properties(lex: Lexeme) -> list:
    """Concise grammatical-property pills (verb voice/defectiveness, case
    government, etc.)."""
    out = []
    if lex.pos == "V":
        kind = lex.extra.get("kind", "")
        label = {
            "TRANS": "transitive", "INTRANS": "intransitive",
            "IMPERS": "impersonal", "DEP": "deponent",
            "SEMIDEP": "semi-deponent", "PERFDEF": "defective (perfect only)",
        }.get(kind)
        if label:
            out.append(label)
        if kind in _CASE_NAME:
            out.append("+ " + _CASE_NAME[kind])
        # No perfect and no supine stem (and not deponent) => defective.
        if (kind not in ("DEP", "SEMIDEP", "PERFDEF")
                and not lex.stems[2] and not lex.stems[3]):
            out.append("defective")
    elif lex.pos == "PREP":
        c = lex.extra.get("case", "")
        if c in _CASE_NAME:
            out.append("+ " + _CASE_NAME[c])
    return out


# A handful of suppletive/irregular pronouns and numerals whose citation form
# cannot be reconstructed reliably from stems + endings.  Everything else
# (nouns, verbs, adjectives, and the regular demonstratives is/hic/ille/...) is
# built by the inflection engine.
_QU_CITATION = {
    "REL": "qui, quae, quod",
    "INTERR": "quis, quid",
    "INDEF": "qui, qua, quod",
    "ADJECT": "qui, quae, quod",
}
_NUM_CITATION = {"du": "duo, duae, duo", "tr": "tres, tria"}


def _citation_override(lex: Lexeme) -> str | None:
    kind = lex.extra.get("kind", "")
    s0 = normalize(lex.stems[0]) if lex.stems[0] else ""
    if lex.pos in ("PRON", "PACK"):
        if kind == "REFLEX":
            return "se"
        if s0 == "qu":
            return _QU_CITATION.get(kind, "qui, quae, quod")
    if lex.pos == "NUM":
        return _NUM_CITATION.get(s0)
    return None


def _nom_forms(an: Analyzer, lex: Lexeme, extra: dict | None = None) -> list:
    """Distinct nominative-singular forms across genders, in citation order
    (masculine/common, feminine, neuter).  Used for adjectives, pronouns, and
    numerals, whose citation form lists the gender variants."""
    forms = []
    for g in ("M", "C", "F", "N", "X"):
        wanted = {"case": "NOM", "number": "S", "gender": g}
        if extra:
            wanted.update(extra)
        f = an.build_form(lex, wanted)
        if f and f not in forms:
            forms.append(f)
    return forms


def _headword(an: Analyzer, lex: Lexeme) -> str:
    """Reconstruct the canonical citation form / principal parts."""
    override = _citation_override(lex)
    if override:
        return override

    pos = lex.pos
    if pos == "N":
        nom = (an.build_form(lex, {"case": "NOM", "number": "S"})
               or an.build_form(lex, {"case": "NOM", "number": "P"})
               or lex.stems[0])
        gen = (an.build_form(lex, {"case": "GEN", "number": "S"})
               or an.build_form(lex, {"case": "GEN", "number": "P"}))
        return f"{nom}, {gen}" if gen and gen != nom else nom

    if pos == "ADJ":
        # Distinct nominative forms in citation order.  Gender C (common) covers
        # two-termination adjectives (insignis, insigne); gender X covers
        # one-termination adjectives (felix).
        nom_forms = _nom_forms(an, lex, {"comparison": "POS"})
        if len(nom_forms) >= 2:
            # Two- or three-termination: bonus, bona, bonum / insignis, insigne.
            return ", ".join(nom_forms)
        # One termination (or undifferentiated): cite with the genitive, e.g.
        # felix, felicis.
        nom = nom_forms[0] if nom_forms else (lex.stems[0] or "")
        gen = an.build_form(
            lex, {"case": "GEN", "number": "S", "comparison": "POS"})
        if gen and gen != nom:
            return f"{nom}, {gen}"
        return nom

    if pos == "V":
        kind = lex.extra.get("kind", "")
        deponent = kind == "DEP"          # deponent: passive form throughout
        semidep = kind == "SEMIDEP"       # semi-deponent: active present, ...
        # ... but a deponent (ausus sum) perfect.  Only a full deponent takes
        # the passive present.
        voice = "PASSIVE" if deponent else "ACTIVE"
        parts = []
        p1 = an.build_form(
            lex, {"tense": "PRES", "voice": voice, "mood": "IND",
                  "person": "1", "number": "S"})
        inf = an.build_form(
            lex, {"tense": "PRES", "voice": voice, "mood": "INF"})
        parts += [p for p in (p1, inf) if p]
        if not deponent and not semidep:
            perf = an.build_form(
                lex, {"tense": "PERF", "voice": "ACTIVE", "mood": "IND",
                      "person": "1", "number": "S"})
            if perf:
                parts.append(perf)
        # 4th principal part: perfect passive participle for most verbs, but the
        # future active participle for the copula and verbs lacking a passive
        # (avoids reconstructing a spurious "futus" for sum -> "futurus").
        ppp = None
        if kind != "TO_BE":
            ppp = an.build_form(
                lex, {"case": "NOM", "number": "S", "gender": "M",
                      "tense": "PERF", "voice": "PASSIVE"}, infl_pos="VPAR")
        if not ppp:
            ppp = an.build_form(
                lex, {"case": "NOM", "number": "S", "gender": "M",
                      "tense": "FUT", "voice": "ACTIVE"}, infl_pos="VPAR")
        if ppp:
            parts.append(ppp + (" sum" if deponent or semidep else ""))
        return ", ".join(parts) if parts else (lex.stems[0] or "")

    if pos == "ADV":
        return an.build_form(lex, {"comparison": "POS"}) or (lex.stems[0] or "")

    if pos == "PREP":
        return lex.stems[0] or ""

    if pos == "NUM":
        # A single numeral entry packs cardinal/ordinal/distributive/adverb
        # stems; cite the cardinal, listing gender variants (duo, duae, duo).
        forms = _nom_forms(an, lex, {"numtype": "CARD"})
        if forms:
            return ", ".join(forms[:3])
        return lex.stems[0] or ""

    if pos in ("PRON", "PACK"):
        # List the gender variants of the nominative singular (qui, quae, quod).
        forms = _nom_forms(an, lex)
        if forms:
            return ", ".join(forms[:3])
        # No nominative (e.g. the reflexive se): fall back to genitive, then
        # accusative, then the bare stem.
        for wanted in ({"case": "GEN", "number": "S"},
                       {"case": "ACC", "number": "S"}):
            f = an.build_form(lex, wanted)
            if f:
                return f
        return lex.stems[0] or ""

    # CONJ, INTERJ, and anything else: show the plain word.
    base = an.build_form(lex, {"case": "NOM", "number": "S"})
    return base or (lex.stems[0] or "")


def _grammar_note(lex: Lexeme) -> str:
    pos = lex.pos
    name = labels.POS_NAME.get(pos, pos)
    bits = [name]
    if pos == "N":
        d = labels.decl_label(lex.decl)
        if d:
            bits.append(f"({d})")
        g = labels.GENDER.get(lex.extra.get("gender", "X"), "")
        if g:
            bits.append(g)
    elif pos == "V":
        c = labels.conj_label(lex.decl, lex.variant)
        if c:
            bits.append(f"({c})")
    elif pos == "ADJ":
        d = labels.decl_label(lex.decl)
        if d:
            bits.append(f"({d})")
    return " ".join(bits)


def render(an: Analyzer, result: Result) -> dict:
    lex = result.lex

    # Headword, applying any prefix/tackon to each principal part.
    if result.head_override:
        head = result.head_override
    else:
        head = _headword(an, lex)
        if result.prefix_text or result.tackon_text:
            parts = head.split(", ")
            if result.prefix_text:
                parts = [result.prefix_text + p for p in parts]
            if result.tackon_text:
                parts = [p + result.tackon_text for p in parts]
            head = ", ".join(parts)

    parses = []
    seen = set()
    for p in result.parses:
        d = p.description.strip()
        if not d or d in seen:
            continue
        seen.add(d)
        parses.append(d)

    meaning, meaning_cases = _extract_cases(lex.meaning)
    props = _properties(lex)
    for name in meaning_cases:
        pill = "+ " + name
        if pill not in props:
            props.append(pill)

    notes = [result.formation] if result.formation else []

    return {
        "headword": head,
        "pos": lex.pos,
        "grammar": _grammar_note(lex),
        "props": props,
        "notes": notes,
        "meaning": meaning,
        "parses": parses,
        "enclitic": result.enclitic,
        "is_unique": result.is_unique,
        "formed": bool(result.formation),
    }


def render_all(an: Analyzer, results) -> list:
    return [render(an, r) for r in results]


def render_lexeme(an: Analyzer, lex: Lexeme) -> dict:
    """Dictionary entry for English->Latin results (no inflection parse)."""
    meaning, meaning_cases = _extract_cases(lex.meaning)
    props = _properties(lex)
    for name in meaning_cases:
        pill = "+ " + name
        if pill not in props:
            props.append(pill)
    return {
        "headword": _headword(an, lex),
        "pos": lex.pos,
        "grammar": _grammar_note(lex),
        "props": props,
        "notes": [],
        "meaning": meaning,
        "parses": [],
        "enclitic": None,
        "is_unique": False,
        "formed": False,
    }


def to_text(entries: list, query: str) -> str:
    if not entries:
        return f"{query}\n  => no analysis found"
    lines = []
    for e in entries:
        head = e["headword"]
        gram = f"  [{e['grammar']}]" if e["grammar"] else ""
        props = f"  ({', '.join(e['props'])})" if e.get("props") else ""
        lines.append(f"{head}{gram}{props}")
        if e["enclitic"]:
            lines.append(f"    {e['enclitic']}")
        for pz in e["parses"]:
            lines.append(f"    · {pz}")
        for note in e["notes"]:
            lines.append(f"    ! {note}")
        if e["meaning"]:
            lines.append(f"    {e['meaning']}")
        lines.append("")
    return "\n".join(lines).rstrip()
