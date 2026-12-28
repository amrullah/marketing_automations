"""Wording in the free text that is known to give poor layouts (ADR 0013 #3). Word rules only, no AI.

Two kinds of word list: clear words are always flagged, words with other meanings ("gold standard") only right beside a
visual word ("gold background"). The lists are short, English only, and maintained by hand.
"""

import re

ABSTRACT = "abstract background"  # what a real place is replaced with


def _any(words: str) -> str:
    """An alternation of the words in a block; "_" stands for a space or a hyphen."""
    return "(?:" + "|".join(re.escape(w).replace("_", r"[\s-]") for w in sorted(words.split(), key=len, reverse=True)) + ")"


# ---- colours
_CLEAR_COLOURS = _any("""navy blue purple violet magenta turquoise teal cyan beige burgundy maroon crimson indigo grey gray
    yellow pink brown""")
_OTHER_COLOURS = _any("""gold golden rose champagne orange silver bronze copper amber emerald ivory cream olive mint plum
    coral black white red green sage charcoal obsidian peach lavender ruby sapphire pearl slate rust wine mustard lime lilac
    scarlet""")
# Part of the colour itself, so it is flagged and removed with it.
_SHADE = _any("deep dark light pale bright burnt muted faint midnight rich vivid dusty pastel neon")
# Beside one of these, a word from the second list is a colour. Not leather or canvas: those are products here.
_VISUAL = _any("""background backdrop tone tones palette gradient hue hues accent accents glow light lighting sky water
    velvet silk satin fabric marble lacquer plaster concrete metal metallic mist wall walls surface waves veining sheen
    shadows""")
_BEFORE = _any("warm cool soft subtle glossy matte brushed polished textured liquid raw")
_COLOUR_WORD = r"(?:[\s-]colou?r(?:ed)?\b)"
_COLOUR = rf"(?:{_SHADE}[\s-])*(?:{_CLEAR_COLOURS}|{_OTHER_COLOURS})\b"
_JOIN = r"(?:\s*,\s*|\s+and\s+|[\s-]to[\s-]|\s*/\s*|-)"
_COLOURS = re.compile(rf"#[0-9a-f]{{6}}\b|#[0-9a-f]{{3}}\b|\b{_COLOUR}(?:{_JOIN}{_COLOUR})*{_COLOUR_WORD}?", re.I)
_IS_CLEAR = re.compile(rf"#|\b{_CLEAR_COLOURS}\b|\b{_SHADE}[\s-]|{_COLOUR_WORD}$", re.I)
_VISUAL_AFTER = re.compile(rf"[\s-]+{_VISUAL}\b", re.I)
_VISUAL_BEFORE = re.compile(rf"\b{_BEFORE}[\s-]+$", re.I)

# ---- real places
_CLEAR_PLACES = _any("""terrace penthouse skyline rooftop balcony cityscape infinity_pool living_room hotel_lobby
    city_street""")
_OTHER_PLACES = _any("""desert forest city beach kitchen garden street mountain mountains pool resort office restaurant cafe
    bar park island lake ocean jungle bedroom bathroom villa""")
_SCENE = _any("empty luxury misty blurred foggy sunny sunlit deserted soft_focus")
_SCENE_AFTER = _any("""background backdrop scene scenery landscape interior view at_dusk at_dawn at_night at_sunset
    at_sunrise at_twilight at_golden_hour dune dunes""")
_PLACES = re.compile(
    rf"\b(?:{_SCENE}\s+)*(?:(?:dusk|night|city)\s+)?{_CLEAR_PLACES}\b"
    rf"|\b(?:{_SCENE}\s+)+{_OTHER_PLACES}\b|\b{_OTHER_PLACES}(?=\s+{_SCENE_AFTER}\b)", re.I)

# ---- plain phrases
_CAMERA = re.compile(
    r"\b\d{2,3}\s?mm(?:\s+lens)?\b"
    r"|\b(?:4|8|16)k(?=\s*(?:$|[.,;:!)]|render|resolution|quality|uhd))(?:\s+(?:render|resolution|quality|uhd))?\b"
    r"|\b(?:octane|unreal engine|v-ray|vray|ray[\s-]trac(?:ed|ing))(?:\s+render(?:ing)?)?\b|\b3d[\s-]render(?:ing)?\b"
    r"|\b(?:soft\s+)?bokeh\b|\b(?:shallow\s+)?depth of field\b|\bf/\d(?:\.\d)?\b|\b(?:macro|telephoto|wide)[\s-]lens\b"
    r"|\bwide[\s-]angle(?:\s+lens)?\b|\bshot on [\w\s-]*?(?:film|camera)\b|\bmedium format film\b"
    r"|\b(?:fine|film)\s+grain\b|\b(?:photo|hyper)-?realistic\b"
    r"|\b(?:editorial\s+)?(?:product|interior|architectural|macro|editorial|studio|still life)\s+photography"
    r"(?:\s+style)?\b", re.I)

_NOTHING = _any("""text texts words lettering typography logo logos watermark watermarks object objects product products people
    person button buttons""")
_NO = rf"(?:no|without(?:\s+any)?)\s+{_NOTHING}\b(?!\s+(?:on|over|across|covering|near|under|behind|above|below)\b)"
_ABSENCE = re.compile(rf"\b{_NO}(?:\s*,\s*(?:and\s+)?{_NO}|\s+(?:and|or)\s+{_NO})*", re.I)

_SIDE = r"(?:left|right|top|bottom|upper|lower|cent(?:er|re)|middle)"
_PART = r"(?:third|half|quarter|side|part|area|corner|section)"
_EMPTY = r"(?:(?:vast|ample|large|generous|clean|plenty of)\s+)*(?:empty|negative|blank|clear)"
_FOR = r"(?:\s+for\s+(?:the\s+)?(?:copy|text|headline|headline copy|overlay|typography))?"
_AREA = re.compile(
    rf"\b{_EMPTY}\s+(?:space|area|room)\s+(?:in|on|at|to)\s+the\s+{_SIDE}(?:\s+(?:left|right|sky))?(?:\s+{_PART})?\b{_FOR}"
    rf"|\b{_EMPTY}\s+(?:space|area|room)\s+(?:above|below)\b{_FOR}"
    rf"|\b{_EMPTY}\s+{_SIDE}(?:\s+{_PART})?\b{_FOR}"
    rf"|\bcent(?:ered|red)\s+(?:empty|negative)\s+space\b{_FOR}"
    rf"|\b{_SIDE}\s+{_PART}\s+(?:empty|blank|clear)\b", re.I)
_FOR_END = re.compile(_FOR.rstrip("?") + "$", re.I)
_PLACEMENT = (("left", r"\bleft\b(?!\s+(?:right))"), ("right", r"\bright\b"), ("top", r"\b(?:top|upper|above)\b"),
              ("bottom", r"\b(?:bottom|lower|below)\b"), ("centre", r"\b(?:cent(?:er|re|ered|red)|middle)\b"))

REASONS = {
    "camera": "Camera and render terms have no effect on a layout.",
    "absence": "The style decides the content. Wording like this can make the AI leave out or hide a field.",
    "colour": "The brand kit decides the colours, so a named colour can't be followed.",
    "place": "The builder draws shapes and can't make photos. A real place often ends up in the product's spot.",
    "area": "A fixed empty area squeezes the text or leaves a hole. Use Text placement instead.",
}
LABELS = {"camera": "Remove", "absence": "Remove", "colour": "Remove", "place": "Use an abstract background"}


def _colours(text: str):
    for m in _COLOURS.finditer(text):
        if (_IS_CLEAR.search(m[0]) or _VISUAL_AFTER.match(text, m.end()) or _VISUAL_BEFORE.search(text, 0, m.start())):
            yield m


def _placement(wording: str) -> str:
    """Where the text belongs. In "upper right" the upper part is what makes room for a headline."""
    found = [name for name, rule in _PLACEMENT if re.search(rule, wording, re.I)]
    return next((n for n in found if n in ("top", "bottom")), found[0])


def _tidy(text: str) -> str:
    """Repair what removing a phrase leaves behind: double commas, stray spaces, a dangling start."""
    text = re.sub(r"\ba(?=\s+abstract\b)", "an", re.sub(r"\bA(?=\s+abstract\b)", "An", text))
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r"\s+([,.;:!?])", r"\1", text)
    text = re.sub(r"([,;:])(?:\s*[,;:])+", r"\1", text)
    text = re.sub(r"[,;:]\s*([.!?])", r"\1", text)
    return re.sub(r"^[\s,;:.]+|[\s,;:]+$", "", text)


def _fix(kind: str, text: str, m: re.Match) -> dict:
    replacement, sets, label = "", {}, LABELS.get(kind)
    if kind == "place":
        replacement, sets = ABSTRACT, {"background": "landscape"}
    elif kind == "area":
        sets = {"placement": _placement(m[0])}
        label = f"Use Text placement: {sets['placement']}"
    return {"label": label, "text": _tidy(text[:m.start()] + replacement + text[m.end():]), "sets": sets}


def check_wording(text: str) -> list[dict]:
    """What to point out, in the order of the text. `fix.text` is the whole text once that finding is fixed."""
    found = [(kind, m) for kind, matches in (
        ("camera", _CAMERA.finditer(text)), ("absence", _ABSENCE.finditer(text)), ("area", _AREA.finditer(text)),
        ("place", _PLACES.finditer(text)), ("colour", _colours(text))) for m in matches]
    out, end = [], 0
    for kind, m in sorted(found, key=lambda f: f[1].start()):
        if m.start() < end:  # part of a phrase that is already pointed out
            continue
        end = m.end()
        wording = _FOR_END.sub("", m[0]) if kind == "area" else m[0]
        out.append({"kind": kind, "wording": wording, "start": m.start(), "end": m.start() + len(wording),
                    "reason": REASONS[kind], "fix": _fix(kind, text, m)})
    return out
