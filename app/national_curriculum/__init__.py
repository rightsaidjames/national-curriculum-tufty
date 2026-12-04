# National Curriculum browser for the Pimoroni Tufty 2350 (Badgeware)
#
# Browse the draft national curriculum in England (2028) offline: subjects,
# key stages, strands, statements, guidance, examples, aims and glossaries.
# Data is bundled in data/ (built from oaknational/national-curriculum-dataset
# by tools/build_data.py).
#
# Controls: UP/DOWN move or scroll (hold to repeat), B open, A back,
# C page down, HOME exit.
#
# Contains public sector information licensed under the Open Government Licence v3.0.

import gc
import os
import sys

APP_DIR = "/system/apps/national_curriculum"
try:
    os.chdir(APP_DIR)
except OSError:
    pass
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

import nc_pages

badge.mode(HIRES | VSYNC)
badge.default_clear = None

# --- Look and feel (all text/background pairs meet WCAG AA, 4.5:1 or better) ---
BG = color.rgb(16, 24, 40)
PANEL = color.rgb(30, 41, 59)
TEXT = color.rgb(248, 250, 252)      # 15.9:1 on BG, 13.4:1 on PANEL
MUTED = color.rgb(203, 213, 225)     # 11:1 on BG, 9.3:1 on PANEL
LABEL = color.rgb(253, 224, 71)      # section labels, 12.8:1 on BG
ACCENT = color.rgb(29, 78, 216)      # selected row (white text 6.7:1)
OUTLINE = color.rgb(250, 204, 21)    # focus outline
TAG_BG = color.rgb(254, 243, 199)    # tag chips
TAG_TEXT = color.rgb(30, 41, 59)     # 13.4:1 on TAG_BG

W, H = 320, 240
HEADER_H = 26
FOOTER_H = 20
PAD = 8
VIEW_TOP = HEADER_H + 4
VIEW_BOTTOM = H - FOOTER_H - 2
VIEW_H = VIEW_BOTTOM - VIEW_TOP
SCROLL_STEP = 28
REPEAT_DELAY = 350
REPEAT_EVERY = 90

STYLE_PT = {"h": 15, "p": 13, "muted": 12, "bullet": 13, "sub": 12, "label": 12}
ITEM_PT = 13
ITEM_SUB_PT = 11


def _load_font():
    # The app's own font (Lexend plus IPA and maths glyphs, built by tools/build_font.py),
    # then a system Lexend, then the built-in bitmap font
    for path in (APP_DIR + "/fonts/curriculum-sans.af", "fonts/curriculum-sans.af",
                 "/system/assets/fonts/lexend.af", "/assets/fonts/lexend.af"):
        try:
            return font.load(path), True
        except Exception:
            pass
    return font.absolute, False


FONT, IS_VECTOR = _load_font()
screen.font = FONT
screen.antialias = image.X2 if IS_VECTOR else image.OFF


def fsize(pt):
    return pt if IS_VECTOR else 1


# Characters the font can't draw -> plain fallbacks (from data/index.json)
GLYPH_MAP = {}
# Letter + combining mark sequences -> the font's single glyph for them
COMPOSE = []


def _drawable(ch):
    try:
        w, _ = screen.measure_text(ch, font_size=fsize(13))
        return w > 0
    except Exception:
        return False


def _build_glyph_map(glyphs, compose):
    for seq, glyph in compose.items():
        if _drawable(glyph):
            COMPOSE.append((seq, glyph))
    for ch, fallback in glyphs.items():
        if not _drawable(ch):
            GLYPH_MAP[ch] = fallback


def fix(text):
    """Swap undrawable characters for fallbacks, and escape '[' (text() markup)."""
    for seq, glyph in COMPOSE:
        if seq in text:
            text = text.replace(seq, glyph)
    if GLYPH_MAP:
        for ch, fb in GLYPH_MAP.items():
            if ch in text:
                text = text.replace(ch, fb)
    return text.replace("[", "[[")


def measure_h(text, w, pt):
    _, h = screen.measure_text(text, rect(0, 0, w, 2000), font_size=fsize(pt))
    return int(h + 0.999)


def draw_text(text, x, y, w, h, pt):
    screen.text(text, rect(x, y, w, h), font_size=fsize(pt))


def text_w(text, pt):
    w, _ = screen.measure_text(text, font_size=fsize(pt))
    return int(w)


def box(x, y, w, h, c):
    screen.pen = c
    screen.rectangle(x, y, w, h)


def outline(x, y, w, h, c, t=2):
    screen.pen = c
    screen.rectangle(x, y, w, t)
    screen.rectangle(x, y + h - t, w, t)
    screen.rectangle(x, y, t, h)
    screen.rectangle(x + w - t, y, t, h)


# --- Page view -----------------------------------------------------------------

class PageView:
    """Lays out one page (blocks, then optional selectable items) and scrolls it."""

    def __init__(self, spec):
        self.spec = spec
        self.title = fix(spec["title"])
        self.index = 0
        self.scroll = 0
        self.rows = []    # (kind, y, h, payload) in page coordinates
        self._layout()

    def _layout(self):
        y = 0
        text_w_ = W - 2 * PAD
        for style, text in self.spec["blocks"]:
            pt = STYLE_PT.get(style, 13)
            t = fix(text)
            indent = 0
            if style == "bullet":
                indent = 12
            elif style == "sub":
                indent = 26
            if style in ("label", "h") and y > 0:
                y += 6
            h = measure_h(t, text_w_ - indent, pt)
            self.rows.append(("block", y, h, (style, t, indent, pt)))
            y += h + 4
        if self.spec["blocks"] and self.spec["items"]:
            y += 4
        self.first_item_row = len(self.rows)
        for it in self.spec["items"]:
            t = fix(it["text"])
            th = measure_h(t, text_w_ - 20, ITEM_PT)
            sub = fix(it["sub"]) if it.get("sub") else None
            sh = measure_h(sub, text_w_ - 20, ITEM_SUB_PT) if sub else 0
            tags = ", ".join(it.get("tags") or ())
            tagh = (ITEM_SUB_PT + 8) if tags else 0
            h = 8 + th + (sh + 2 if sub else 0) + (tagh + 2 if tags else 0) + 6
            self.rows.append(("item", y, h, (t, th, sub, sh, fix(tags))))
            y += h + 4
        self.height = y

    @property
    def is_list(self):
        return bool(self.spec["items"])

    def selected(self):
        return self.spec["items"][self.index] if self.is_list else None

    def _item_row(self, i):
        return self.rows[self.first_item_row + i]

    def _clamp(self):
        self.scroll = max(0, min(self.scroll, max(0, self.height - VIEW_H)))

    def _reveal(self):
        _, y, h, _ = self._item_row(self.index)
        if self.index == 0:
            self.scroll = 0 if y + h <= VIEW_H else y   # keep the intro visible
        if y < self.scroll:
            self.scroll = y
        elif y + h > self.scroll + VIEW_H:
            self.scroll = y + h - VIEW_H if h <= VIEW_H else y
        self._clamp()

    def down(self, page=False):
        if not self.is_list:
            self.scroll += (VIEW_H - 24) if page else SCROLL_STEP
            self._clamp()
            return
        _, y, h, _ = self._item_row(self.index)
        if y + h > self.scroll + VIEW_H and not page:
            self.scroll += SCROLL_STEP   # finish reading a tall row first
            self._clamp()
            return
        n = len(self.spec["items"])
        if page:
            # Jump to the first row that starts below the current view
            target = self.index
            while target < n - 1 and self._item_row(target)[1] < self.scroll + VIEW_H:
                target += 1
            self.index = target
        elif self.index < n - 1:
            self.index += 1
        self._reveal()

    def up(self):
        if not self.is_list:
            self.scroll -= SCROLL_STEP
            self._clamp()
            return
        _, y, h, _ = self._item_row(self.index)
        if y < self.scroll:
            self.scroll = max(y, self.scroll - SCROLL_STEP)
            return
        if self.index > 0:
            self.index -= 1
            _, y, h, _ = self._item_row(self.index)
            if h > VIEW_H:
                self.scroll = y + h - VIEW_H   # enter a tall row from its end
                self._clamp()
                return
            self._reveal()
        else:
            self.scroll = 0

    def draw(self):
        for n, (kind, y, h, data) in enumerate(self.rows):
            top = VIEW_TOP + y - self.scroll
            if top + h < VIEW_TOP - 2 or top > VIEW_BOTTOM:
                continue
            if kind == "block":
                style, t, indent, pt = data
                screen.pen = LABEL if style == "label" else (MUTED if style in ("muted", "sub") else TEXT)
                if style in ("bullet", "sub"):
                    box(PAD + indent - 9, top + pt // 2, 4, 4, screen.pen)
                    screen.pen = MUTED if style == "sub" else TEXT
                draw_text(t, PAD + indent, top, W - 2 * PAD - indent, h + 4, pt)
            else:
                i = n - self.first_item_row
                sel = i == self.index
                t, th, sub, sh, tags = data
                box(PAD, top, W - 2 * PAD, h, ACCENT if sel else PANEL)
                if sel:
                    outline(PAD, top, W - 2 * PAD, h, OUTLINE)
                    screen.pen = TEXT
                    screen.text(">", vec2(PAD + 5, top + 6), font_size=fsize(ITEM_PT))
                screen.pen = TEXT
                yy = top + 6
                draw_text(t, PAD + 16, yy, W - 2 * PAD - 20, th + 4, ITEM_PT)
                yy += th + 2
                if sub:
                    screen.pen = MUTED if not sel else TEXT
                    draw_text(sub, PAD + 16, yy, W - 2 * PAD - 20, sh + 4, ITEM_SUB_PT)
                    yy += sh + 2
                if tags:
                    tw = text_w(tags, ITEM_SUB_PT) + 10
                    box(PAD + 16, yy, tw, ITEM_SUB_PT + 6, TAG_BG)
                    screen.pen = TAG_TEXT
                    screen.text(tags, vec2(PAD + 21, yy + 2), font_size=fsize(ITEM_SUB_PT))
        self._scrollbar()

    def _scrollbar(self):
        if self.height <= VIEW_H:
            return
        track = VIEW_H
        bar = max(16, track * VIEW_H // self.height)
        pos = (track - bar) * self.scroll // max(1, self.height - VIEW_H)
        box(W - 4, VIEW_TOP, 3, track, PANEL)
        box(W - 4, VIEW_TOP + pos, 3, bar, MUTED)

    def position(self):
        if self.is_list:
            return "%d of %d" % (self.index + 1, len(self.spec["items"]))
        if self.height <= VIEW_H:
            return ""
        return "%d%%" % (100 * self.scroll // max(1, self.height - VIEW_H))


# --- App -------------------------------------------------------------------------

class App:
    def __init__(self):
        self.error = None
        try:
            index = nc_pages.load_json("data/index.json")
        except Exception as e:
            index = None
            self.error = "Couldn't read data/index.json (%s). Copy the whole app folder, including data/." % e
        self.stack = []
        self.pending = None     # (label, fn) to run on the next frame, after drawing "Loading"
        self.held_since = None
        self.last_repeat = 0
        if index:
            _build_glyph_map(index.get("glyphs") or {}, index.get("compose") or {})
            self.browser = nc_pages.Browser(index)
            self.stack.append(PageView(self.browser.home()))

    def open_selected(self):
        it = self.stack[-1].selected()
        if not it or not it.get("open"):
            return
        # Opening a subject reads its JSON file, so show a loading frame first
        label = "Loading %s..." % it["text"] if len(self.stack) == 1 else "Opening..."
        self.pending = (label, it["open"])

    def back(self):
        if len(self.stack) > 1:
            self.stack.pop()
            if len(self.stack) == 1:
                self.browser.close_subject()   # free the subject's data
                gc.collect()

    def _repeat(self, button):
        """True on press, then repeatedly while held."""
        now = badge.ticks
        if badge.pressed(button):
            self.held_since = now
            self.last_repeat = now
            return True
        if badge.held(button) and self.held_since is not None:
            if now - self.held_since > REPEAT_DELAY and now - self.last_repeat > REPEAT_EVERY:
                self.last_repeat = now
                return True
        return False

    def update(self):
        screen.pen = BG
        screen.clear()

        if self.error:
            self._header("National curriculum")
            screen.pen = TEXT
            draw_text(fix(self.error), PAD, 40, W - 2 * PAD, 160, 13)
            self._footer("HOME: exit")
            return None

        if self.pending is not None:
            label, fn = self.pending
            if label is not None:
                # First frame: show the message; run the work on the next frame
                self.pending = (None, fn)
                self._header(self.stack[-1].title)
                screen.pen = TEXT
                draw_text(fix(label), PAD, 100, W - 2 * PAD, 40, 15)
                return None
            self.pending = None
            try:
                spec = fn()
                gc.collect()
                if spec is not None:
                    self.stack.append(PageView(spec))
            except Exception as e:
                self.error = "Couldn't open that page: %s" % e
                return None

        view = self.stack[-1]
        if self._repeat(BUTTON_DOWN):
            view.down()
        elif self._repeat(BUTTON_UP):
            view.up()
        if badge.pressed(BUTTON_C):
            view.down(page=True)
        if badge.pressed(BUTTON_B):
            self.open_selected()
        elif badge.pressed(BUTTON_A):
            self.back()
            view = self.stack[-1]

        view.draw()
        # Header and footer last, so scrolled content never draws over them
        self._header(view.title, view.position())
        hints = ["UP/DOWN: %s" % ("move" if view.is_list else "scroll")]
        if view.is_list:
            hints.append("B: open")
        if len(self.stack) > 1:
            hints.append("A: back")
        hints.append("C: page")
        self._footer("   ".join(hints))
        return None

    def _header(self, title, right=""):
        box(0, 0, W, HEADER_H, PANEL)
        rw = text_w(right, 11) if right else 0
        screen.pen = TEXT
        # One line, cut with an ellipsis if it's too long
        screen.text(title, rect(PAD, 5, W - 3 * PAD - rw, 18), font_size=fsize(12), overflow=ELLIPSES)
        if right:
            screen.pen = MUTED
            screen.text(right, vec2(W - PAD - rw, 6), font_size=fsize(11))

    def _footer(self, hint):
        box(0, H - FOOTER_H, W, FOOTER_H, BG)
        screen.pen = MUTED
        draw_text(hint, PAD, H - FOOTER_H + 3, W - 2 * PAD, 16, 11)


app = App()
run(app.update)
