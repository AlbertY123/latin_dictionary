"""Command-line Latin dictionary lookup.

Usage:
    python cli.py rosam                 # Latin -> English (any inflected form)
    python cli.py "amaverunt"
    python cli.py -e king               # English -> Latin
    python cli.py                       # interactive prompt

In interactive mode, prefix a query with ':e ' for an English -> Latin search.
"""

import sys

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

from latindict.analyzer import Analyzer
from latindict.render import render_all, render_lexeme, to_text


def main(argv):
    an = Analyzer()

    def lookup_latin(word):
        results = an.analyze(word)
        print(to_text(render_all(an, results), word))
        print()

    def lookup_english(phrase):
        lexes = an.search_english(phrase)
        entries = [render_lexeme(an, lx) for lx in lexes]
        print(to_text(entries, phrase))
        print()

    args = argv[1:]
    if args:
        if args[0] in ("-e", "--english"):
            lookup_english(" ".join(args[1:]))
        else:
            for word in args:
                lookup_latin(word)
        return

    print("Latin dictionary. Type a word (any form), or blank line to quit.")
    print("Prefix with ':e ' for an English → Latin search, e.g.  :e king")
    while True:
        try:
            word = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not word:
            break
        if word.startswith(":e "):
            lookup_english(word[3:].strip())
        else:
            lookup_latin(word)


if __name__ == "__main__":
    main(sys.argv)
