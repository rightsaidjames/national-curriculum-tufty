# National Curriculum browser for Tufty 2350

A [Badgeware](https://badgewa.re) app for the Pimoroni Tufty 2350 that lets you browse the **draft national curriculum in England (2028)** offline. The data comes from Oak National Academy's [national-curriculum-dataset](https://github.com/oaknational/national-curriculum-dataset) (release [`natcurric-2028/v0.1.0`](https://github.com/oaknational/national-curriculum-dataset/releases/tag/natcurric-2028/v0.1.0)) and is bundled with the app, so it needs no WiFi or API key.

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

A statement page shows the full statement ("Pupils should be taught to…") and its sub-statements. It also shows French, Spanish and German graphemes and translations for languages, guidance on selecting content (history), non-statutory guidance, and examples. Non-statutory and higher-tier content is labelled in text, not just by colour.

## Controls

| Button | Action |
| :--- | :--- |
| `UP` / `DOWN` | Move through a list or scroll a page. Hold to repeat. A tall row scrolls before the selection moves on. |
| `B` | Open |
| `A` | Back |
| `C` | Page down |
| `HOME` | Exit |

## Install

1. Tap RESET twice to put the Tufty in disk mode.
2. Run:

   ```bash
   tools/install.sh
   ```

   This copies `app/national_curriculum/`, including about 1.4 MB of data, to `apps/national_curriculum/` on the drive. If your drive isn't at `/Volumes/TUFTY`, pass its path, for example `tools/install.sh /Volumes/Tufty2350`.
3. Eject the drive and open **National Curriculum** from the menu.

The app uses Lexend from `assets/fonts/lexend.af` on the drive if it's there. Otherwise it falls back to the built-in Absolute bitmap font.

## Updating the data

When the dataset publishes a new release, rebuild the bundled data and reinstall:

```bash
python3 tools/build_data.py --release natcurric-2028/v0.2.0
```

The script downloads the release's SQLite file into `.cache/` (git-ignored), checks it against the release's published SHA-256 checksum, and writes `app/national_curriculum/data/`. That folder holds `index.json` plus one JSON file per subject, from about 9 KB (drama) to 300 KB (English). The app loads only the subject you open, and frees it when you go back to the subject list.

## How the data is shown

- **The curriculum's words are unchanged.** Only notation the badge can't draw is rewritten for display: LaTeX maths becomes plain text (`$$2\frac{1}{4} \div \frac{3}{8}$$` → `2 1/4 ÷ 3/8`, `\sqrt{3}` → `√3`, column vectors → `(3, 5)`). Unicode mathematical italics (𝑥) become plain letters. Everything else, including curly quotes and dashes, is kept as written.
- **Characters the font might lack.** Accents, IPA phoneme symbols and maths signs are kept. At start-up the app checks which of them the font can draw, and swaps any it can't for a fallback (`≤` → `<=`, `√` → `sqrt`, `é` → `e`). `data/index.json` lists every non-ASCII character in the data with its fallback.
- **Statements** are composed the same way as the interface's `composeStatement()`: the strand's stem (default "Pupils should be taught") plus the descriptors' connectors (`to`, `how to`, `about`).
- **Order.** Key stages and years follow age order. The dataset doesn't record the authored order of strands, sub-strands or content descriptors (its files are sorted by IRI), so they're listed alphabetically. Aims, practices, guidance and examples keep their source positions.

## Development

```bash
python3 -m unittest discover -s tests
```

```bash
python3 tests/sim.py
```

`tests/sim.py` stubs Badgeware's globals and loads the real app with the bundled data. It then opens every reachable page through the UI (about 6,200) using scripted button presses, and scrolls each one to the end and back. It checks for crashes, unescaped text markup, scroll bounds, and characters the font can't draw. It pretends the font lacks two characters to test the fallbacks. Use `--quick` to crawl one subject.

| File | Purpose |
| :--- | :--- |
| `app/national_curriculum/__init__.py` | UI: page layout, scrolling lists and text, navigation, font checks |
| `app/national_curriculum/nc_pages.py` | Pure page building from the subject data (runs on MicroPython and CPython) |
| `app/national_curriculum/data/` | Bundled data built from the dataset release |
| `tools/build_data.py` | Downloads and verifies a release, then builds `data/` |
| `tools/install.sh` | Copies the app to the Tufty |
| `tests/` | Unit tests and the headless simulator |

## Licence

Contains public sector information licensed under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/). The data is from national-curriculum-dataset release `natcurric-2028/v0.1.0`.

This is the draft curriculum. The statutory curriculum is the one the Department for Education publishes. This project isn't made or endorsed by Oak National Academy or the Department for Education.
