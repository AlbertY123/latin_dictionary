"""Human-readable expansions of Whitaker's terse grammatical codes."""

CASE = {
    "NOM": "nominative", "VOC": "vocative", "GEN": "genitive",
    "LOC": "locative", "DAT": "dative", "ABL": "ablative", "ACC": "accusative",
    "X": "", "GEN.": "genitive",
}
NUMBER = {"S": "singular", "P": "plural", "X": ""}
GENDER = {"M": "masculine", "F": "feminine", "N": "neuter",
          "C": "common", "X": ""}
TENSE = {
    "PRES": "present", "IMPF": "imperfect", "FUT": "future",
    "PERF": "perfect", "PLUP": "pluperfect", "FUTP": "future perfect", "X": "",
}
VOICE = {"ACTIVE": "active", "PASSIVE": "passive", "X": ""}
MOOD = {"IND": "indicative", "SUB": "subjunctive", "IMP": "imperative",
        "INF": "infinitive", "X": ""}
PERSON = {"1": "1st person", "2": "2nd person", "3": "3rd person",
          "0": "", "X": ""}
COMPARISON = {"POS": "positive", "COMP": "comparative", "SUPER": "superlative",
              "X": ""}
PPL = {"PPL": "participle"}

DECL_ORDINAL = {"1": "1st", "2": "2nd", "3": "3rd", "4": "4th", "5": "5th",
                "9": "indeclinable/uninflected", "0": ""}


def decl_label(decl: str) -> str:
    """Noun/adjective declension phrase."""
    if decl in ("1", "2", "3", "4", "5"):
        return f"{DECL_ORDINAL[decl]} declension"
    if decl == "9":
        return "indeclinable"
    return ""


def conj_label(conj: str, variant: str = "0") -> str:
    """Verb conjugation phrase.

    Whitaker folds the traditional 4th conjugation (audio, -ire) into class
    "3 4", and the i-stem 3rd (capio) into "3 3"; classes 5-8 are irregular.
    We translate back to the conjugation numbers a student expects.
    """
    if conj == "1":
        return "1st conjugation"
    if conj == "2":
        return "2nd conjugation"
    if conj == "3":
        if variant == "4":
            return "4th conjugation"
        return "3rd conjugation"
    if conj == "4":
        return "4th conjugation"
    if conj in ("5", "6", "7", "8"):
        return "irregular"
    return ""

POS_NAME = {
    "N": "noun", "V": "verb", "VPAR": "participle", "ADJ": "adjective",
    "ADV": "adverb", "PREP": "preposition", "PRON": "pronoun",
    "NUM": "numeral", "CONJ": "conjunction", "INTERJ": "interjection",
    "PACK": "pronoun", "SUPINE": "supine", "X": "",
}

# Kind codes that carry useful info.
NOUN_KIND = {
    "S": "singular only", "M": "plural or singular",
    "A": "abstract", "G": "group/collective", "N": "proper name",
    "P": "person", "T": "thing", "L": "locale", "W": "place where",
}
VERB_KIND = {
    "TRANS": "transitive", "INTRANS": "intransitive", "IMPERS": "impersonal",
    "DEP": "deponent", "SEMIDEP": "semi-deponent", "PERFDEF": "perfect definite",
    "DAT": "+ dative", "ABL": "+ ablative", "GEN": "+ genitive",
    "X": "",
}
PREP_CASE = {
    "ABL": "takes the ablative", "ACC": "takes the accusative",
    "GEN": "takes the genitive",
}


def case_number_gender(feats: dict) -> str:
    parts = []
    for key, table in (("case", CASE), ("number", NUMBER), ("gender", GENDER)):
        v = feats.get(key)
        if v and table.get(v):
            parts.append(table[v])
    return " ".join(parts)


def verb_features(feats: dict) -> str:
    order = [
        ("tense", TENSE), ("voice", VOICE), ("mood", MOOD),
        ("person", PERSON), ("number", NUMBER),
    ]
    parts = []
    for key, table in order:
        v = feats.get(key)
        if v and table.get(v):
            parts.append(table[v])
    return " ".join(parts)


def describe_parse(pos: str, feats: dict) -> str:
    """One line describing what grammatical form was entered."""
    if pos == "V":
        return verb_features(feats)
    if pos in ("VPAR", "SUPINE"):
        cng = case_number_gender(feats)
        vf = " ".join(
            s for s in (
                TENSE.get(feats.get("tense", "X"), ""),
                VOICE.get(feats.get("voice", "X"), ""),
                "participle" if pos == "VPAR" else "supine",
            ) if s
        )
        return f"{cng}, {vf}" if cng else vf
    if pos in ("N", "PRON", "NUM"):
        return case_number_gender(feats)
    if pos == "ADJ":
        cng = case_number_gender(feats)
        comp = COMPARISON.get(feats.get("comparison", "X"), "")
        if comp and comp != "positive":
            return f"{cng} ({comp})" if cng else comp
        return cng
    if pos == "ADV":
        comp = COMPARISON.get(feats.get("comparison", "X"), "")
        return comp if comp and comp != "positive" else "adverb"
    return ""
