# National Curriculum browser - page building (pure Python, no hardware).
#
# Turns the bundled JSON (built by tools/build_data.py) into pages for the UI.
# A page is a dict:
#   title   header text
#   blocks  [(style, text)] shown first; styles: "h" heading, "p" paragraph,
#           "muted" secondary text, "bullet", "sub" (indented bullet), "label"
#   items   [{"text", "sub", "tags", "open"}] selectable rows; "open" is a
#           zero-argument function returning the next page (or None)
# A page with items is a list; without, it's a scrolling text page.
#
# Runs on MicroPython and CPython (for tests), so it sticks to the common subset.

import json

LANGUAGES = {"en": "English", "fr": "French", "es": "Spanish", "de": "German"}
DATA_DIR = "data"


def page(title, blocks=None, items=None):
    return {"title": title, "blocks": blocks or [], "items": items or []}


def item(text, open_fn=None, sub=None, tags=None):
    return {"text": text, "sub": sub, "tags": tags or [], "open": open_fn}


def load_json(path):
    with open(path, "r") as f:
        return json.load(f)


def _paras(style, text):
    """One block per source line (the data keeps the curriculum's line breaks)."""
    return [(style, line) for line in (text or "").split("\n") if line.strip()]


def _statement(stem, text, conn):
    """'Pupils should be taught to' + descriptor, like the interface's statementOf()."""
    lead = ""
    if stem:
        lead = stem[:-3] if stem.endswith("...") else stem
        # The group stem may cover several connectors ("to/about"); use this descriptor's
        for joined in (" to/about", " how to/about", " to", " how to", " about"):
            if lead.endswith(joined):
                lead = lead[: -len(joined)]
                break
        lead = lead.strip() + " "
    if conn:
        return lead + conn + " " + text
    return (lead + text) if lead and stem and not stem.endswith(":") else text


class Browser:
    """Builds pages for one curriculum index and the subject currently open."""

    def __init__(self, index, data_dir=DATA_DIR, loader=load_json):
        self.index = index
        self.data_dir = data_dir
        self.loader = loader
        self.subject = None       # the open subject's data (dropped on leaving it)
        self.subject_slug = None

    # --- Top level -------------------------------------------------------------
    def home(self):
        items = []
        for s in self.index["subjects"]:
            items.append(item(s["title"], self._opener(self.subject_menu, s["slug"])))
        items.append(item("About this app and data", self.about_app))
        return page(self.index.get("title") or "National curriculum", items=items)

    def about_app(self):
        blocks = [("h", self.index.get("title") or "National curriculum")]
        blocks.append(("label", "Data"))
        blocks.append(("p", "national-curriculum-dataset, release " + self.index.get("release", "?")))
        blocks.append(("muted", self.index.get("dataset", "")))
        blocks.append(("label", "Licence"))
        blocks.append(("p", self.index.get("attribution", "")))
        return page("About", blocks)

    def _opener(self, fn, *args):
        return lambda: fn(*args)

    def open_subject(self, slug):
        if self.subject_slug != slug:
            self.subject = None   # free the previous subject before loading the next
            self.subject = self.loader(self.data_dir + "/" + slug + ".json")
            self.subject_slug = slug
        return self.subject

    def close_subject(self):
        self.subject = None
        self.subject_slug = None

    # --- Subject ---------------------------------------------------------------
    def subject_menu(self, slug):
        s = self.open_subject(slug)
        items = [
            item("By key stage", self.key_stages),
            item("By strand", self.strands),
        ]
        if s["aims"]:
            items.append(item("Aims", self.aims))
        if s.get("practices"):
            items.append(item(s["practices"]["title"], self.practices))
        if s["glossary"]:
            items.append(item("Glossary", self.glossary))
        if s.get("rationale") or s.get("tools"):
            items.append(item("About " + s["title"].lower() if s["title"] != "English" else "About English",
                              self.about_subject))
        return page(s["title"], items=items)

    def about_subject(self):
        s = self.subject
        blocks = [("h", s["title"])] + _paras("p", s.get("rationale"))
        if s.get("tools"):
            blocks.append(("label", "Technological tools and data sets"))
            blocks += _paras("p", s["tools"])
        return page("About " + s["title"], blocks)

    def aims(self):
        s = self.subject
        blocks = [("h", "Aims")]
        for a in s["aims"]:
            blocks += [("bullet", line) if n == 0 else ("p", line) for n, line in enumerate(a.split("\n")) if line.strip()]
        return page(s["title"] + ": aims", blocks)

    def practices(self):
        p = self.subject["practices"]
        blocks = _paras("p", p.get("intro"))
        if p.get("note"):
            blocks += _paras("muted", p["note"])
        items = [item(it["title"], self._opener(self.practice, n)) for n, it in enumerate(p["items"])]
        return page(p["title"], blocks, items)

    def practice(self, n):
        it = self.subject["practices"]["items"][n]
        blocks = [("h", it["title"])] + [("bullet", st) for st in it["statements"]]
        return page(self.subject["practices"]["title"], blocks)

    def glossary(self):
        items = [item(g["term"], self._opener(self.glossary_term, n)) for n, g in enumerate(self.subject["glossary"])]
        return page(self.subject["title"] + ": glossary", items=items)

    def glossary_term(self, n):
        g = self.subject["glossary"][n]
        blocks = [("h", g["term"])] + _paras("p", g["def"])
        blocks += self._examples(g.get("examples"))
        return page("Glossary", blocks)

    # --- Key stage view --------------------------------------------------------
    def key_stages(self):
        s = self.subject
        items = [item(k["title"], self._opener(self.key_stage, n), sub=k.get("desc"))
                 for n, k in enumerate(s["key_stages"])]
        return page(s["title"] + ": key stages", items=items)

    def key_stage(self, n):
        s = self.subject
        k = s["key_stages"][n]
        items = []
        for gi in k["groups"]:
            g = s["groups"][gi]
            label = g["title"]
            if g["years"]:
                label = g["when"] + ": " + g["title"]
            sub = g["strand"] if g.get("sub") else None
            items.append(item(label, self._opener(self.group, gi), sub=sub))
        return page("%s, %s" % (s["title"], k["title"]), _paras("muted", k.get("desc")), items)

    # --- Strand view -----------------------------------------------------------
    def strands(self):
        s = self.subject
        items = []
        for n, st in enumerate(s["strands"]):
            items.append(item(st["title"], self._opener(self.strand, n)))
        return page(s["title"] + ": strands", items=items)

    def strand(self, n):
        s = self.subject
        st = s["strands"][n]
        blocks = _paras("muted", st.get("desc"))
        if not st["subs"]:
            return self._groups_page(st["title"], blocks, st["groups"])
        items = [item(sub["title"], self._opener(self.sub_strand, n, m)) for m, sub in enumerate(st["subs"])]
        # Content taught at the strand level itself (rare), listed after its sub-strands
        for gi in st["groups"]:
            g = s["groups"][gi]
            items.append(item(g["when"], self._opener(self.group, gi), sub=g["title"]))
        return page(st["title"], blocks, items)

    def sub_strand(self, n, m):
        sub = self.subject["strands"][n]["subs"][m]
        return self._groups_page(sub["title"], _paras("muted", sub.get("desc")), sub["groups"])

    def _groups_page(self, title, blocks, group_ids):
        s = self.subject
        if len(group_ids) == 1 and not blocks:
            return self.group(group_ids[0])
        items = [item(s["groups"][gi]["when"], self._opener(self.group, gi)) for gi in group_ids]
        return page(title, blocks, items)

    # --- Content ---------------------------------------------------------------
    def group(self, gi):
        s = self.subject
        g = s["groups"][gi]
        blocks = [("label", g["when"])]
        if g.get("sub"):
            blocks.append(("muted", g["strand"]))
        if g.get("stem"):
            blocks.append(("p", g["stem"]))
        items = []
        for di in g["items"]:
            d = s["descriptors"][di]
            items.append(item(d["text"], self._opener(self.descriptor, di, gi), tags=[_flag_text(f) for f in d["flags"]]))
        return page("%s: %s" % (s["title"], g["title"]), blocks, items)

    def descriptor(self, di, gi):
        s = self.subject
        g = s["groups"][gi]
        d = s["descriptors"][di]
        blocks = [("label", "%s, %s" % (g["when"], g["title"]))]
        blocks += _paras("h", _statement(g.get("stem"), d["text"], d["conn"]))
        if d["flags"]:
            blocks.append(("muted", ", ".join(_flag_text(f) for f in d["flags"])))
        for lang, gr in d.get("graphemes") or ():
            blocks.append(("bullet", "%s: %s" % (LANGUAGES.get(lang, lang), gr)))
        for sd in d["subs"]:
            text = (sd["conn"] + " " + sd["text"]) if sd["conn"] else sd["text"]
            lines = [line for line in text.split("\n") if line.strip()]
            if sd["flags"]:
                lines[0] = lines[0] + " (" + ", ".join(_flag_text(f) for f in sd["flags"]) + ")"
            blocks.append(("bullet", lines[0]))
            blocks += [("sub", line) for line in lines[1:]]
            for lang, tr in sd.get("translations") or ():
                blocks.append(("sub", "%s: %s" % (LANGUAGES.get(lang, lang), tr)))
            for gtext in sd.get("guidance") or ():
                blocks += [("sub", "Guidance: " + line) for line in gtext.split("\n") if line.strip()]
            for lang, ex in sd.get("examples") or ():
                prefix = "Example: " if lang == "en" else "Example (%s): " % LANGUAGES.get(lang, lang)
                blocks += [("sub", prefix + line) for line in ex.split("\n") if line.strip()]
        if d.get("selection"):
            blocks.append(("label", "Guidance on selecting content"))
            blocks += _paras("p", d["selection"])
        if d.get("guidance"):
            blocks.append(("label", "Non-statutory guidance"))
            for gtext in d["guidance"]:
                blocks += _paras("p", gtext)
        blocks += self._examples(d.get("examples"))
        return page("%s: %s" % (s["title"], g["title"]), blocks)

    def _examples(self, examples):
        if not examples:
            return []
        blocks = [("label", "Examples" if len(examples) > 1 else "Example")]
        for lang, ex in examples:
            lines = [line for line in ex.split("\n") if line.strip()]
            if lang != "en" and lines:
                lines[0] = "%s: %s" % (LANGUAGES.get(lang, lang), lines[0])
            blocks += [("bullet", lines[0])] + [("sub", line) for line in lines[1:]] if lines else []
        return blocks


def _flag_text(flag):
    return {"Non-statutory": "Non-statutory", "Higher": "Higher tier"}.get(flag, flag)
