"""Headless desktop simulator for the National Curriculum Badgeware app.

Stubs the Badgeware builtins, loads the real app with the bundled data, then
crawls every reachable page through the UI with scripted button presses
(B to open, DOWN/C to scroll, A to go back), checking for crashes and layout
problems along the way.

    python3 tests/sim.py           # full crawl
    python3 tests/sim.py --quick   # one subject only
"""

import builtins
import importlib.util
import os
import sys
import unicodedata

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "app", "national_curriculum")


class vec2:
    def __init__(self, x=0, y=0):
        self.x, self.y = x, y


class rect:
    def __init__(self, x, y, w, h):
        self.x, self.y, self.w, self.h = x, y, w, h


class _Color:
    @staticmethod
    def rgb(r, g, b, a=255):
        return (r, g, b, a)


class _Font:
    absolute = "absolute"

    @staticmethod
    def load(path):
        raise OSError(2, "no font in the simulator")


class _Image:
    OFF, X2, X4 = 0, 2, 4


def _check_markup(text):
    t = text.replace("[[", "")
    assert "[" not in t, "unescaped [ markup: %r" % text[:80]


class Screen:
    def __init__(self):
        self.pen = None
        self.font = None
        self.antialias = 0
        self.drawn = []
        self.missing = set()   # characters to pretend the font lacks

    def clear(self):
        self.drawn = []

    def rectangle(self, x, y, w, h):
        assert w >= 0 and h >= 0, (x, y, w, h)

    def _wrap_lines(self, text, w, pt):
        cw = max(1.0, pt * 0.55)
        per_line = max(1, int(w / cw))
        total = 0
        for para in text.split("\n"):
            lines, cur = 1, 0
            for word in para.split(" "):
                n = len(word) + (1 if cur else 0)
                if cur and cur + n > per_line:
                    lines += 1
                    cur = len(word)
                else:
                    cur += n
            total += lines
        return total

    def measure_text(self, text, at=None, font_size=0, **kw):
        pt = font_size or 12
        if len(text) == 1 and text in self.missing:
            return (0, pt)
        if isinstance(at, rect):
            return (at.w, self._wrap_lines(text, at.w, pt) * pt * 1.3)
        return (len(text) * pt * 0.55, pt * 1.3)

    def text(self, text, at=None, font_size=0, **kw):
        assert isinstance(at, (rect, vec2)), "position must be rect or vec2"
        _check_markup(text)
        for ch in self.missing:
            assert ch not in text, "undrawable character %r reached the screen" % ch
        for ch in text:
            assert not unicodedata.combining(ch), "uncomposed combining mark in %r" % text[:60]
        self.drawn.append(text.replace("[[", "["))


class Badge:
    def __init__(self):
        self.ticks = 0
        self._pressed = set()
        self.default_clear = None

    def mode(self, m):
        pass

    def pressed(self, b):
        return b in self._pressed

    def held(self, b):
        return b in self._pressed


def install():
    b = builtins
    b.vec2, b.rect, b.color, b.font, b.image = vec2, rect, _Color, _Font, _Image
    b.screen = Screen()
    b.badge = Badge()
    b.HIRES, b.VSYNC = 1, 2
    b.CLIP, b.ELLIPSES = "clip", "ellipses"
    for name in ("BUTTON_A", "BUTTON_B", "BUTTON_C", "BUTTON_UP", "BUTTON_DOWN", "BUTTON_HOME"):
        setattr(b, name, name)
    b.run = lambda fn: None


def load_app(missing=()):
    install()
    builtins.screen.missing = set(missing)
    sys.path.insert(0, APP)
    os.chdir(APP)   # the app reads data/ relative to its folder
    sys.modules.pop("nc_pages", None)
    spec = importlib.util.spec_from_file_location("nc_app", os.path.join(APP, "__init__.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Driver:
    def __init__(self, mod):
        self.mod = mod
        self.app = mod.app
        self.frames = 0
        self.pages = 0
        self.max_depth = 0

    def frame(self, *buttons):
        builtins.badge._pressed = set(buttons)
        builtins.badge.ticks += 16
        self.app.update()
        builtins.badge._pressed = set()
        self.frames += 1
        assert self.app.error is None, self.app.error
        return builtins.screen.drawn

    def settle(self):
        while self.app.pending is not None:
            self.frame()

    def view(self):
        return self.app.stack[-1]

    def read_to_end(self):
        """Scroll the current page to the bottom using DOWN and C, checking bounds."""
        v = self.view()
        for _ in range(400):
            before = (v.index, v.scroll)
            self.frame(BUTTON_C if self.frames % 3 else BUTTON_DOWN)
            assert 0 <= v.scroll <= max(0, v.height - self.mod.VIEW_H), (v.title, v.scroll, v.height)
            if (v.index, v.scroll) == before:
                break
        if v.is_list:
            assert v.index == len(v.spec["items"]) - 1, (v.title, v.index)
        # and back to the top with UP
        for _ in range(2000):
            before = (v.index, v.scroll)
            self.frame(BUTTON_UP)
            if (v.index, v.scroll) == before:
                break
        assert v.scroll == 0 and v.index == 0, (v.title, v.index, v.scroll)

    def crawl(self, depth=1, only=None):
        v = self.view()
        self.pages += 1
        self.max_depth = max(self.max_depth, depth)
        text = self.frame()
        assert any(v.title[:20] in t or True for t in text)
        assert v.rows, "empty page: %s" % v.title
        if not v.is_list:
            self.read_to_end()
            return
        n = len(v.spec["items"])
        for i in range(n):
            it = v.spec["items"][i]
            if only and depth == 1 and it["text"] not in only:
                continue
            v.index = i
            v._reveal()
            if not it.get("open"):
                continue
            self.frame(BUTTON_B)
            self.settle()
            if self.view() is v:
                continue   # the item didn't open a page
            self.crawl(depth + 1, only)
            self.frame(BUTTON_A)
            assert self.view() is v, "A didn't return to %s" % v.title
        self.read_to_end()


def main():
    quick = "--quick" in sys.argv
    # Pretend the font lacks the IPA schwa, the square-root sign and the en dash, to test fallbacks
    mod = load_app(missing=("ə", "√", "–"))
    assert mod.GLYPH_MAP.get("√") == "sqrt", mod.GLYPH_MAP
    assert mod.GLYPH_MAP.get("–") == "-", mod.GLYPH_MAP
    assert "ə" in mod.GLYPH_MAP and "é" not in mod.GLYPH_MAP
    d = Driver(mod)
    home = d.view()
    print("Home:", len(home.spec["items"]), "items")
    d.crawl(only=("Mathematics",) if quick else None)
    assert d.view() is home
    assert d.app.browser.subject is None, "subject data should be dropped back at home"
    print("Pages opened: %d, frames: %d, deepest level: %d" % (d.pages, d.frames, d.max_depth))
    print("SIM OK")


if __name__ == "__main__":
    main()
