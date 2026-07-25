# Latin Dictionary

A basic but accurate Latin dictionary in the style of
[Whitaker's Words](https://latin-words.com/). Enter a Latin word in **any**
inflected form and it returns the dictionary entry (headword / principal parts,
part of speech, declension or conjugation, gender, grammatical requirements)
together with every way the form you typed can be parsed. An English → Latin
mode is also included.

It is a **morphological analyzer**, not just a word list: it stores word *stems*
plus a table of inflectional *endings*, splits your input into `stem + ending`,
and reports every grammatically compatible dictionary entry.

## How it works

Built directly on William Whitaker's **public-domain** data files (bundled in
`whitakers-words/`):

| File | Role |
|------|------|
| `DICTLINE.GEN`  | ~39,000 dictionary entries: up to 4 stems + POS/gender/declension codes + meanings |
| `INFLECTS.LAT`  | the full table of endings, each tagged with the declension/conjugation, features, and stem it attaches to |
| `UNIQUES.LAT`   | irregular fully-formed words |
| `ADDONS.LAT`    | prefixes, suffixes, and tackons for word formation |

The engine (`latindict/`):

1. `data.py` parses the files into a stem index and an ending index.
2. `analyzer.py` splits the input every possible way and matches
   `stem + ending` pairs against compatible entries (matching part of speech,
   declension/conjugation, variant, and stem position). Enclitics (`-que`,
   `-ne`, `-ve`) are stripped and re-analysed; the copula *sum* is supplied.
   When a word is not found directly, it falls back to word formation, peeling
   off known prefixes, tackons, and derivational suffixes from `ADDONS.LAT`
   (e.g. *superamo* = prefix *super-* + *amo*).
3. `render.py` reconstructs the citation form (e.g. *rosa, rosae*;
   *amo, amare, amavi, amatus*) and describes each parse.
4. `english.py` indexes the English glosses for reverse lookup.

## Running it

Requires only Python 3 (no third-party packages).

### Web app

```
python app.py            # http://localhost:8000
python app.py 8080       # custom port
```

Open the page, type a word, and toggle **Latin → English** / **English → Latin**.

### Deploy on Render

The app is ready for [Render](https://render.com) (free tier). It binds to
`0.0.0.0` and reads the port from the `PORT` environment variable, both of which
Render provides automatically.

**Option A — Blueprint (one click, uses `render.yaml`):**

1. Push this repo to GitHub (already done if you're reading this there).
2. In Render: **New +** → **Blueprint** → connect this repository.
3. Render reads `render.yaml`, creates the web service, and deploys. Wait for
   "Live", then open the `.onrender.com` URL.

**Option B — Manual (no blueprint):**

1. In Render: **New +** → **Web Service** → connect this repository.
2. Set:
   - **Runtime:** Python 3
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `python app.py`
   - **Instance Type:** Free
3. Click **Create Web Service**. When it's "Live", open the URL.

No environment variables need to be set by hand — `PORT` is injected by Render.
(The free instance sleeps after inactivity and takes a few seconds to wake on
the first request.)

### Command line

```
python cli.py rosam            # -> rosa, rosae [noun 1st decl. fem.] accusative singular
python cli.py amaverunt
python cli.py -e king          # English -> Latin
python cli.py                  # interactive
```

## Examples

| Input | Result |
|-------|--------|
| `rosam` | *rosa, rosae* : accusative singular |
| `amaverunt` | *amo, amare, amavi, amatus* : perfect active indicative 3rd person plural |
| `est` | *sum, esse, fui, futurus* : present active indicative 3rd person singular |
| `regis` | *rex, regis* (gen. sg.) **and** *rego, regere...* (2nd sg. pres.) |
| `-e brave` | magnanimus, valorosus, bonus, ... |

## Notes / limitations

Covers everyday classical Latin: nouns, verbs, adjectives, pronouns, numerals,
prepositions, participles, the irregular verbs, enclitics, and prefix / suffix /
tackon word formation. Suffix derivation depends on the base stem aligning with
the stored suffix form, so a few rare derived words with stem alternations
won't resolve; word formation is used only as a fallback when the word is not
found directly.
