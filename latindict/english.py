"""English -> Latin search: index the English meanings of every dictionary
entry so an English word returns the Latin words that mean it."""

from __future__ import annotations

import re

from .data import Lexicon

_WORD = re.compile(r"[a-z]+")
# Extremely common English words that would match almost everything.
_STOP = {
    "a", "an", "the", "of", "to", "and", "or", "in", "on", "at", "for",
    "with", "by", "as", "be", "is", "was", "are", "were", "it", "its",
    "that", "this", "from", "into", "etc", "esp", "e", "g", "one", "who",
    "which", "such", "used", "also", "not", "but",
}


def _tokens(text: str):
    return [w for w in _WORD.findall(text.lower()) if w not in _STOP]


class EnglishIndex:
    def __init__(self, lexicon: Lexicon):
        self.lx = lexicon
        self.index = {}                 # english word -> set of lexeme indices
        for idx, lex in enumerate(lexicon.lexemes):
            for w in set(_tokens(lex.meaning)):
                self.index.setdefault(w, set()).add(idx)

    def search(self, query: str, limit: int = 60):
        words = _tokens(query)
        if not words:
            return []
        # Lexemes must contain every query word (AND search).
        sets = [self.index.get(w, set()) for w in words]
        if not all(sets):
            # Fall back to entries containing at least one word.
            hits = set().union(*sets) if any(sets) else set()
        else:
            hits = set.intersection(*sets)
        scored = [(self._score(idx, words), idx) for idx in hits]
        scored.sort(key=lambda t: t[0])
        return [idx for _, idx in scored[:limit]]

    def _score(self, idx: int, words):
        lex = self.lx.lexemes[idx]
        meaning = lex.meaning.lower()
        toks = _tokens(meaning)
        # Position of the first query word among the senses (earlier = better).
        try:
            pos = min(toks.index(w) for w in words if w in toks)
        except ValueError:
            pos = 99
        # Whole-word phrase match bonus.
        phrase = " ".join(words)
        exact = 0 if re.search(rf"\b{re.escape(phrase)}\b", meaning) else 1
        # Prefer common words (freq flag).
        freq = lex.flags[3] if len(lex.flags) > 3 else "X"
        freq_rank = "ABCDEFGHIJKX".find(freq)
        if freq_rank < 0:
            freq_rank = 11
        return (exact, pos, freq_rank, len(meaning))
