"""Build the app's bundled data from a national-curriculum-dataset release.

    python3 tools/build_data.py                          # default release
    python3 tools/build_data.py --release natcurric-2028/v0.1.0
    python3 tools/build_data.py --sqlite path/to/national-curriculum-2028.sqlite

Downloads the release's SQLite file (checked against its published SHA-256),
then writes app/national_curriculum/data/index.json and one JSON file per
subject. The curriculum's words are kept as they are; only notation the badge
can't draw is rewritten for display (LaTeX maths, typographic quotes and
dashes, Unicode mathematical italic letters).
"""

import argparse
import hashlib
import json
import os
import re
import sqlite3
import sys
import unicodedata
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "app", "national_curriculum", "data")
CACHE = os.path.join(ROOT, ".cache")
REPO = "oaknational/national-curriculum-dataset"
DEFAULT_RELEASE = "natcurric-2028/v0.1.0"
SQLITE_NAME = "national-curriculum-2028.sqlite"

ATTRIBUTION = "Contains public sector information licensed under the Open Government Licence v3.0."

# Characters kept in the data that a badge font might not have, with a plain
# fallback the app substitutes only if the font can't draw the character.
GLYPH_FALLBACKS = {
    "≤": "<=", "≥": ">=", "≠": "!=", "≈": "~", "√": "sqrt",
    "π": "pi", "θ": "theta", "λ": "lambda", "β": "beta", "α": "alpha",
    "œ": "oe", "Œ": "OE", "ā": "a", "²": "^2", "³": "^3", "¹": "^1",
    "×": "x", "÷": "/", "°": " degrees", "½": "1/2", "¼": "1/4", "¾": "3/4",
    "→": "->", "ß": "ss", "⅓": "1/3", "⁄": "/",
    "‘": "'", "’": "'", "‚": "'", "‛": "'", "′": "'",
    "“": '"', "”": '"', "„": '"', "″": '"',
    "‐": "-", "‑": "-", "‒": "-", "–": "-", "—": "-", "−": "-", "…": "...",
    "⁰": "^0", "⁴": "^4", "⁵": "^5", "⁶": "^6", "⁷": "^7", "⁸": "^8", "⁹": "^9", "ⁿ": "^n",
}
GLYPH_FALLBACKS.update({chr(0x2080 + i): str(i) for i in range(10)})


# --- Text for display -------------------------------------------------------------

# Only spacing is normalised; every other character is kept as written, and the
# app swaps any the font can't draw for its GLYPH_FALLBACKS entry at run time.
_SPACES = {"\u00a0": " ", "\u2009": " ", "\u202f": " ", "\u200b": ""}
_LATEX_SYMBOLS = {r"\times": "×", r"\div": "÷", r"\pi": "π", r"\theta": "θ",
                  r"\leq": "≤", r"\geq": "≥", r"\neq": "≠", r"\approx": "≈",
                  r"\pm": "±", r"\cdot": "·", r"\degree": "°", r"\circ": "°",
                  r"\,": " ", r"\ ": " ", r"\left": "", r"\right": ""}

UNHANDLED = set()


def _braced(s, i):
    """Return (content, next_index) for a {...} group starting at s[i] == '{'."""
    depth = 0
    for j in range(i, len(s)):
        if s[j] == "{":
            depth += 1
        elif s[j] == "}":
            depth -= 1
            if depth == 0:
                return s[i + 1:j], j + 1
    return s[i + 1:], len(s)


def _wrap(expr):
    expr = expr.strip()
    return expr if re.fullmatch(r"[\w.?²³√]+", expr) else "(" + expr + ")"


def latex_to_text(src):
    """Convert the small amount of LaTeX in the dataset to readable plain text."""
    out = []
    i = 0
    while i < len(src):
        if src.startswith(r"\frac", i) and src[i + 5:i + 6] == "{":
            num, i = _braced(src, i + 5)
            den, i = _braced(src, i) if src[i:i + 1] == "{" else ("", i)
            # A mixed number like 2\frac{1}{4} reads as "2 1/4"
            if out and out[-1][-1:].isdigit():
                out.append(" ")
            out.append(_wrap(latex_to_text(num)) + "/" + _wrap(latex_to_text(den)))
            continue
        if src.startswith(r"\sqrt", i):
            j = i + 5
            root = ""
            if src[j:j + 1] == "[":  # \sqrt[3]{125} -> ³√125
                k = src.index("]", j)
                n = src[j + 1:k].strip()
                root = {"2": "", "3": "³"}.get(n, "^" + n)
                j = k + 1
            if src[j:j + 1] == "{":
                body, i = _braced(src, j)
                out.append(root + "√" + _wrap(latex_to_text(body)))
                continue
        if src.startswith(r"\begin{pmatrix}", i):
            # A column vector, written inline: (3, 5)
            start = i + len(r"\begin{pmatrix}")
            end = src.find(r"\end{pmatrix}", start)
            end = len(src) if end < 0 else end
            cells = [latex_to_text(c).strip() for row in src[start:end].split("\\\\") for c in row.split("&")]
            out.append("(" + ", ".join(c for c in cells if c) + ")")
            i = end + len(r"\end{pmatrix}")
            continue
        if src.startswith(r"\vec", i) and src[i + 4:i + 5] == "{":
            body, i = _braced(src, i + 4)
            out.append(latex_to_text(body))
            continue
        if src.startswith(r"\begin{", i) or src.startswith(r"\end{", i):
            _, i = _braced(src, src.index("{", i))
            continue
        if src[i] == "^":
            j = i + 1
            if src[j:j + 1] == "{":
                body, i = _braced(src, j)
            else:
                body, i = src[j:j + 1], j + 1
            body = latex_to_text(body)
            out.append({"2": "²", "3": "³", "1": "¹"}.get(body, "^" + _wrap(body)))
            continue
        if src[i] == "_":
            j = i + 1
            if src[j:j + 1] == "{":
                body, i = _braced(src, j)
            else:
                body, i = src[j:j + 1], j + 1
            out.append(latex_to_text(body))
            continue
        if src[i] == "\\":
            m = re.match(r"\\([a-zA-Z]+|.)", src[i:])
            cmd = m.group(0)
            if cmd in _LATEX_SYMBOLS:
                out.append(_LATEX_SYMBOLS[cmd])
            elif cmd == "\\\\":
                out.append("\n")
            else:
                UNHANDLED.add(cmd)
                out.append(cmd[1:])
            i += len(cmd)
            continue
        if src[i] in "{}":
            i += 1
            continue
        out.append(src[i])
        i += 1
    return "".join(out)


def display(text):
    """Display form of a curriculum text (same words, badge-friendly notation)."""
    if not text:
        return ""
    text = re.sub(r"\$\$(.*?)\$\$", lambda m: latex_to_text(m.group(1)), text, flags=re.S)
    out = []
    for ch in text:
        if ch in _SPACES:
            out.append(_SPACES[ch])
        elif 0x1D400 <= ord(ch) <= 0x1D7FF:
            out.append(unicodedata.normalize("NFKC", ch))  # mathematical italic x -> x
        else:
            out.append(ch)
    text = "".join(out)
    # Tidy spaces but keep the source's line breaks
    lines = [" ".join(line.split()) for line in text.split("\n")]
    return "\n".join(line for line in lines if line)


# --- Release download -----------------------------------------------------------------

def fetch_release(release):
    base = "https://github.com/%s/releases/download/%s/" % (REPO, release)
    folder = os.path.join(CACHE, release.replace("/", "_"))
    os.makedirs(folder, exist_ok=True)
    paths = {}
    for name in ("checksums-sha256.txt", SQLITE_NAME):
        path = os.path.join(folder, name)
        if not os.path.exists(path):
            print("Downloading", base + name)
            req = urllib.request.Request(base + name, headers={"User-Agent": "national-curriculum-tufty-build"})
            with urllib.request.urlopen(req, timeout=60) as r, open(path + ".part", "wb") as f:
                f.write(r.read())
            os.replace(path + ".part", path)
        paths[name] = path
    sums = {}
    for line in open(paths["checksums-sha256.txt"]):
        parts = line.split()
        if len(parts) == 2:
            sums[parts[1].lstrip("*")] = parts[0]
    digest = hashlib.sha256(open(paths[SQLITE_NAME], "rb").read()).hexdigest()
    if sums.get(SQLITE_NAME) != digest:
        os.remove(paths[SQLITE_NAME])
        sys.exit("Checksum mismatch for %s - deleted, run again" % SQLITE_NAME)
    print("Checksum OK:", SQLITE_NAME)
    return paths[SQLITE_NAME]


# --- Build ----------------------------------------------------------------------------

def slug_of(uri, prefix):
    tail = uri.rsplit("/", 1)[1]
    return tail[len(prefix):] if tail.startswith(prefix) else tail


def compose_stem(stem, connectors):
    """Mirror of the interface's composeStatement(): the stem plus to/how to/about."""
    stem = (stem or "").strip() or "Pupils should be taught"
    present = set(c for c in connectors if c)
    if not present:
        return None if stem == "Pupils should be taught" else display(stem)
    lead = "to" if "to" in present else ("how to" if "how to" in present else None)
    parts = [p for p in (lead, "about" if "about" in present else None) if p]
    text = "%s %s" % (stem, "/".join(parts))
    return display(text if text.endswith("...") else text + "...")


def build(db_path, release):
    db = sqlite3.connect(db_path)
    db.row_factory = sqlite3.Row
    q = lambda sql, *a: db.execute(sql, a).fetchall()

    status = {r["id"]: r["name"] for r in q("select id, name from statutory_status")}
    tier = {r["id"]: r["name"] for r in q("select id, name from pupil_tier")}
    csg = {r["id"]: display(r["description"]) for r in q("select id, description from content_selection_guidance")}
    ks_rows = {r["id"]: r for r in q("select * from key_stage")}
    yg_rows = {r["id"]: r for r in q("select * from year_group")}

    def flags(row):
        f = []
        if "non-statutory" in status[row["statutory_status_id"]].lower():
            f.append("Non-statutory")
        if "higher" in tier.get(row["pupil_tier_id"], "").lower():
            f.append("Higher")
        return f

    def guidance_for(col, id_):
        return [display(r["description"]) for r in
                q("select description from supporting_guidance where %s=? order by guidance_position" % col, id_)]

    def examples_for(col, id_):
        return [[r["language"], display(r["description"])] for r in
                q("select language, description from example where %s=? order by example_position" % col, id_)]

    index = {"release": release, "dataset": "https://github.com/%s/releases/tag/%s" % (REPO, release),
             "title": display(q("select name from curriculum")[0]["name"]),
             "attribution": ATTRIBUTION, "subjects": [], "glyphs": {}}
    used_chars = set()
    sequences = set()

    for s in q("select s.*, sg.name as group_name from subject s join subject_group sg on sg.id=s.subject_group_id order by s.name"):
        slug = slug_of(s["uri"], "subject-")
        out = {"slug": slug, "title": display(s["name"]), "group": display(s["group_name"]),
               "rationale": display(s["subject_rationale"]),
               "tools": display(s["technological_tools_and_data_sets"]),
               "aims": [display(r["name"]) for r in q("select name from aim where subject_id=? order by aim_position", s["id"])],
               "practices": None, "glossary": [], "key_stages": [], "strands": [], "groups": [], "descriptors": []}

        pg = q("select * from subject_practice_group where subject_id=?", s["id"])
        if pg:
            pg = pg[0]
            out["practices"] = {"title": display(pg["name"]), "intro": display(pg["description"]),
                                "note": display(pg["note"]), "items": []}
            for p in q("select * from subject_practice where subject_practice_group_id=? order by subject_practice_position", pg["id"]):
                out["practices"]["items"].append({"title": display(p["name"]), "statements": [
                    display(r["description"]) for r in q(
                        "select description from subject_practice_statement where subject_practice_id=? "
                        "order by subject_practice_statement_position", p["id"])]})

        for g in q("select gt.* from glossary_term gt join glossary g on g.id=gt.glossary_id where g.subject_id=? order by lower(gt.name)", s["id"]):
            out["glossary"].append({"term": display(g["name"]), "def": display(g["description"]),
                                    "examples": examples_for("glossary_term_id", g["id"])})

        # Content groups taught by this subject (via its schemes)
        groups = q("""select distinct cg.* from content_group cg
                      join content_group_scheme cgs on cgs.content_group_id=cg.id
                      join scheme sc on sc.id=cgs.scheme_id where sc.subject_id=?""", s["id"])
        desc_index = {}

        def add_descriptor(cd_id):
            if cd_id in desc_index:
                return desc_index[cd_id]
            cd = q("select * from content_descriptor where id=?", cd_id)[0]
            d = {"text": display(cd["name"]), "conn": cd["descriptor_connector"] or "", "flags": flags(cd),
                 "type": cd["type"], "guidance": guidance_for("content_descriptor_id", cd_id),
                 "examples": examples_for("content_descriptor_id", cd_id), "subs": []}
            if cd["content_selection_guidance_id"]:
                d["selection"] = csg[cd["content_selection_guidance_id"]]
            gr = [[lang, display(cd["graphemes_" + lang])] for lang in ("fr", "es", "de") if cd["graphemes_" + lang]]
            if gr:
                d["graphemes"] = gr
            for sc in q("select * from sub_content_descriptor where content_descriptor_id=? order by lower(name)", cd_id):
                sd = {"text": display(sc["name"]), "conn": sc["descriptor_connector"] or "", "flags": flags(sc),
                      "guidance": guidance_for("sub_content_descriptor_id", sc["id"]),
                      "examples": examples_for("sub_content_descriptor_id", sc["id"])}
                tr = [[lang, display(sc["name_" + lang])] for lang in ("fr", "es", "de") if sc["name_" + lang]]
                if tr:
                    sd["translations"] = tr
                d["subs"].append(sd)
            desc_index[cd_id] = len(out["descriptors"])
            out["descriptors"].append(d)
            return desc_index[cd_id]

        group_rows = []
        for cg in groups:
            if cg["strand_id"]:
                st = q("select * from strand where id=?", cg["strand_id"])[0]
                sub = None
            else:
                sub = q("select * from sub_strand where id=?", cg["sub_strand_id"])[0]
                st = q("select * from strand where id=?", sub["strand_id"])[0]
            kss = sorted((ks_rows[r["key_stage_id"]] for r in q(
                "select sc.key_stage_id from content_group_scheme cgs join scheme sc on sc.id=cgs.scheme_id "
                "where cgs.content_group_id=? and sc.subject_id=?", cg["id"], s["id"])), key=lambda k: k["lower_age_boundary"])
            ygs = sorted((yg_rows[r["year_group_id"]] for r in q(
                "select year_group_id from content_group_year_group where content_group_id=?", cg["id"])),
                key=lambda y: y["lower_age_boundary"])
            cds = [r["id"] for r in q(
                "select cd.id from content_group_content_descriptor x join content_descriptor cd on cd.id=x.content_descriptor_id "
                "where x.content_group_id=? order by lower(cd.name)", cg["id"])]
            conns = [r["descriptor_connector"] for r in q(
                "select cd.descriptor_connector from content_group_content_descriptor x "
                "join content_descriptor cd on cd.id=x.content_descriptor_id where x.content_group_id=?", cg["id"])]
            if ygs:
                nums = [y["name"].split()[-1] for y in ygs]
                when = ("Year " + nums[0]) if len(nums) == 1 else ("Years " + ", ".join(nums[:-1]) + " and " + nums[-1])
            else:
                nums = [k["name"].split()[-1] for k in kss]
                when = ("Key stage " + nums[0]) if len(nums) == 1 else ("Key stages " + " and ".join(nums))
            holder = sub or st
            group_rows.append({
                "sort": ((ygs[0] if ygs else kss[0])["lower_age_boundary"], len(ygs) == 0, display(holder["name"]).lower()),
                "data": {"title": display(holder["name"]), "strand": display(st["name"]),
                         "sub": display(sub["name"]) if sub else None, "when": when,
                         "ks": [k["name"].split()[-1] for k in kss], "years": [int(y["name"].split()[-1]) for y in ygs],
                         "stem": compose_stem(holder["descriptor_stem"], conns),
                         "items": [add_descriptor(i) for i in cds]},
                "strand_id": st["id"], "sub_id": sub["id"] if sub else None,
            })
        group_rows.sort(key=lambda g: g["sort"])
        out["groups"] = [g["data"] for g in group_rows]

        # Key stage view
        # Content that spans several key stages (RSHE's "Key stages 1 and 2") is one entry,
        # not repeated under each key stage. Only single key stages have a description.
        ks_desc = {k["name"].split()[-1]: display(k["description"]) for k in ks_rows.values()}
        spans = []
        for g in out["groups"]:
            if g["ks"] not in spans:
                spans.append(g["ks"])
        spans.sort(key=lambda nums: [int(n) for n in nums])
        for nums in spans:
            title = ("Key stage " + nums[0]) if len(nums) == 1 else ("Key stages " + " and ".join(nums))
            out["key_stages"].append({"nums": nums, "title": title,
                                      "desc": ks_desc[nums[0]] if len(nums) == 1 else "",
                                      "groups": [i for i, g in enumerate(out["groups"]) if g["ks"] == nums]})

        # Strand view (alphabetical: the dataset has no authored order for strands)
        strand_ids = sorted(set(g["strand_id"] for g in group_rows),
                            key=lambda i: q("select name from strand where id=?", i)[0]["name"].lower())
        for sid in strand_ids:
            st = q("select * from strand where id=?", sid)[0]
            entry = {"title": display(st["name"]), "desc": display(st["description"]), "groups": [], "subs": []}
            subs = {}
            for i, g in enumerate(group_rows):
                if g["strand_id"] != sid:
                    continue
                if g["sub_id"] is None:
                    entry["groups"].append(i)
                else:
                    subs.setdefault(g["sub_id"], []).append(i)
            for sub_id in sorted(subs, key=lambda i: q("select name from sub_strand where id=?", i)[0]["name"].lower()):
                sub = q("select * from sub_strand where id=?", sub_id)[0]
                entry["subs"].append({"title": display(sub["name"]), "desc": display(sub["description"]),
                                      "groups": subs[sub_id]})
            out["strands"].append(entry)

        path = os.path.join(OUT, slug + ".json")
        blob = json.dumps(out, ensure_ascii=False, separators=(",", ":"))
        with open(path, "w", encoding="utf-8") as f:
            f.write(blob)
        used_chars.update(ch for ch in blob if ord(ch) > 0x7E)
        sequences.update(m.group(0) for m in COMBINING_SEQ.finditer(blob))
        index["subjects"].append({"slug": slug, "title": out["title"], "group": out["group"],
                                  "key_stages": sorted(set(n for k in out["key_stages"] for n in k["nums"]), key=int),
                                  "bytes": len(blob.encode("utf-8"))})
        print("  %-40s %7d bytes  %3d groups  %4d descriptors" % (
            out["title"], len(blob.encode("utf-8")), len(out["groups"]), len(out["descriptors"])))

    index["glyphs"] = {ch: GLYPH_FALLBACKS.get(ch, _ascii_fallback(ch)) for ch in sorted(used_chars)}
    # Letter + combining mark sequences, each given a private-use code point that
    # tools/build_font.py draws as one glyph (Badgeware has no mark positioning)
    index["compose"] = {seq: chr(0xE000 + n) for n, seq in enumerate(sorted(sequences))}
    with open(os.path.join(OUT, "index.json"), "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, indent=1)
    if UNHANDLED:
        print("WARNING: unhandled LaTeX commands:", sorted(UNHANDLED))
    print("Wrote %d subjects to %s" % (len(index["subjects"]), os.path.relpath(OUT, ROOT)))


# A letter, then combining marks; a double mark (U+035C-U+0362, e.g. the tie in p͡f) takes the next letter too
COMBINING_SEQ = re.compile("[^\u0300-\u036f][\u0300-\u036f]*(?:[\u035c-\u0362][^\u0300-\u036f]|[\u0300-\u035b\u0363-\u036f])")


def _ascii_fallback(ch):
    if unicodedata.combining(ch):
        return ""   # drop a mark the font can't draw rather than show "?"
    base = unicodedata.normalize("NFKD", ch).encode("ascii", "ignore").decode()
    return base or "?"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--release", default=DEFAULT_RELEASE)
    ap.add_argument("--sqlite", help="use a local SQLite file instead of downloading")
    args = ap.parse_args()
    db_path = args.sqlite or fetch_release(args.release)
    os.makedirs(OUT, exist_ok=True)
    for name in os.listdir(OUT):
        if name.endswith(".json"):
            os.remove(os.path.join(OUT, name))
    build(db_path, args.release)


if __name__ == "__main__":
    main()
