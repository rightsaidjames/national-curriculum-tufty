# National Curriculum browser for Tufty 2350

A [Badgeware](https://badgewa.re) app for the Pimoroni Tufty 2350 that lets you browse the **draft national curriculum in England (2028)** offline. The data comes from Oak National Academy's [national-curriculum-dataset](https://github.com/oaknational/national-curriculum-dataset) (release [`natcurric-2028/v0.1.0`](https://github.com/oaknational/national-curriculum-dataset/releases/tag/natcurric-2028/v0.1.0)), published on behalf of the [Department for Education](https://www.gov.uk/government/organisations/department-for-education). The national curriculum data is built once on your machine, then copied to the badge along with the app, so the app doesn't need any internet connection to function. The data isn't included with this repository, but a fetch-and-build script is provided.

The views follow the [national-curriculum-interface](https://github.com/oaknational/national-curriculum-interface): browse a subject by key stage or by strand, read each statement with its non-statutory guidance and examples, and look up aims, subject practices and glossary terms.

## What's in it

```
Subjects (17)
└── Subject
    ├── By key stage → key stage (or span, e.g. RSHE's "Key stages 1 and 2") → content (e.g. "Year 5: Probability") → statements → statement
    ├── By strand    → strand → sub-strand → key stage or year → statements → statement
    ├── Aims
    ├── Subject practices (English, languages, mathematics, physical education)
    ├── Glossary (English, computing) → term
    └── About the subject (rationale, technological tools and data sets)
```

A statement page shows the full statement ("Pupils should be taught to…") and its sub-statements. It also shows French, Spanish and German graphemes and translations for languages, guidance on selecting content (history), non-statutory guidance, and examples. Non-statutory and higher-tier content is labelled.

## Controls

| Button | Action |
| :--- | :--- |
| `UP` / `DOWN` | Move through a list or scroll a page. Hold to repeat. |
| `B` | Open |
| `A` | Back |
| `C` | Page down |
| `HOME` | Exit |

## Install

1. Fetch and build the draft national curriculum data (needs Python 3 and an internet connection):

   ```bash
   python3 tools/build_data.py
   ```

   This downloads release `natcurric-2028/v0.1.0`, checks it and writes `app/national_curriculum/data/` (see [Updating the data](#updating-the-data)). The folder is git-ignored. The install script won't run without it.
2. Tap RESET twice to put the Tufty in disk mode.
3. Run:

   ```bash
   tools/install.sh
   ```

   This copies `app/national_curriculum/`, including about 1.4 MB of data, to `apps/national_curriculum/` on the drive. If your drive isn't at `/Volumes/TUFTY`, pass its path, for example `tools/install.sh /Volumes/Tufty2350`, or change the path in the install script.
4. Eject the drive and open **National Curriculum** from the home screen.

The app brings its own font, `fonts/curriculum-sans.af`, which consists of Lexend plus the IPA phoneme symbols, Greek letters and maths signs that the curriculum uses (see [The font](#the-font)). If that's missing, it uses `assets/fonts/lexend.af`, then the built-in bitmap font.

## Updating the data

When the National Curriculum dataset publishes a new release, rebuild the data and the font, then reinstall the app.

```bash
python3 tools/build_data.py --release natcurric-2028/v0.2.0
```

```bash
uv run --no-project -p 3.12 --with fonttools --with badgeware-fonts==1.0.0 python3 tools/build_font.py
```

 ```bash
   tools/install.sh
```

The first script downloads the release's SQLite file into `.cache/` (git-ignored), checks it against the release's published SHA-256 checksum, and writes `app/national_curriculum/data/`. That folder holds `index.json` plus one JSON file per subject, from about 9 KB (drama) to 300 KB (English).

## The font

`tools/build_font.py` builds `app/national_curriculum/fonts/curriculum-sans.af`:

1. Lexend supplies most glyphs. Noto Sans supplies the ones Lexend lacks (mostly IPA, such as `ɪ ʊ ʏ ɛ ʃ`), scaled to Lexend's cap height. Both come from google/fonts at a pinned commit and are checked against SHA-256 digests.
2. Badgeware draws each glyph at the pen position, with no mark positioning, so a combining mark would land beside its letter. `build_data.py` lists every letter and mark sequence in the data (`aɪ̯`, `ɛ̃`, `p͡f` and so on) under `compose` in `data/index.json`, each with a private-use code point. The font draws each sequence as one glyph there, and the app swaps the sequence for that glyph at draw time. The data itself isn't changed.
3. Pimoroni's [badgeware-fonts](https://github.com/pimoroni/badgeware-fonts) packs the merged font into `.af`, with the settings it uses for its own Lexend (`cap = 81`, `quality = 20`, the `latin` set) plus the extra characters.

Rebuild it after `build_data.py` (needs [uv](https://docs.astral.sh/uv/)):

```bash
uv run --no-project -p 3.12 --with fonttools --with badgeware-fonts==1.0.0 python3 tools/build_font.py
```

The unit tests fail if the font is missing a character the data uses.

## How the data is shown

- **The curriculum's words are unchanged.** Only notation the badge can't draw is rewritten for display: LaTeX maths becomes plain text (`$$2\frac{1}{4} \div \frac{3}{8}$$` → `2 1/4 ÷ 3/8`, `\sqrt{3}` → `√3`, column vectors → `(3, 5)`). Unicode mathematical italics (𝑥) become plain letters. Everything else, including curly quotes and dashes, is kept as written.
- **Characters the font might lack are swapped.** Accents, IPA phoneme symbols and maths signs are kept. At start-up the app checks which of them the font can draw, and swaps any it can't for a fallback (`≤` → `<=`, `√` → `sqrt`, `é` → `e`). `data/index.json` lists every non-ASCII character in the data with its fallback. With the bundled font, nothing needs a fallback.
- **Statements** are composed the same way as the interface's `composeStatement()`: the strand's stem (default "Pupils should be taught") plus the descriptors' connectors (`to`, `how to`, `about`).
- **Order.** Key stages and years follow age order. The dataset doesn't record the authored order of strands, sub-strands or content descriptors (its files are sorted by IRI), so they're listed alphabetically. Aims, practices, guidance and examples keep their source positions.

## Development

Both test suites read `app/national_curriculum/data/`, so run `python3 tools/build_data.py` first.

```bash
python3 -m unittest discover -s tests
```

```bash
python3 tests/sim.py
```

`tests/sim.py` stubs Badgeware's globals and loads the real app with the built data. It then opens every reachable page through the UI (about 6,200) using scripted button presses, and scrolls each one to the end and back. It checks for crashes, unescaped text markup, scroll bounds, and characters the font can't draw. It pretends the font lacks two characters to test the fallbacks. Use `--quick` to crawl one subject.

| File | Purpose |
| :--- | :--- |
| `app/national_curriculum/__init__.py` | UI: page layout, scrolling lists and text, navigation, font checks |
| `app/national_curriculum/nc_pages.py` | Pure page building from the subject data (runs on MicroPython and CPython) |
| `app/national_curriculum/data/` | Data built from the dataset release by `tools/build_data.py` (git-ignored) |
| `app/national_curriculum/fonts/` | Bundled font and its licence (SIL OFL 1.1) |
| `tools/build_data.py` | Downloads and verifies a release, then builds `data/` |
| `tools/build_font.py` | Builds the bundled font from Lexend and Noto Sans |
| `tools/install.sh` | Copies the app to the Tufty |
| `tests/` | Unit tests and the headless simulator |

## Licence

The app's code and the build tools are licensed under the [MIT License](LICENSE). The data and the bundled font are licensed separately:

- **Data** (`app/national_curriculum/data/`): contains public sector information licensed under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/). `tools/build_data.py` builds it from national-curriculum-dataset release `natcurric-2028/v0.1.0` by default.
- **Font** (`app/national_curriculum/fonts/`): a modified version of Lexend and Noto Sans, under the SIL Open Font License 1.1 (`app/national_curriculum/fonts/OFL.txt`).

This is the draft curriculum. The finalised statutory curriculum will be published by the Department for Education. Although this repository's author works for Oak National Academy, this project isn't endorsed by Oak National Academy or the Department for Education. 