"""The guided inputs of a template brief (ADR 0013 #1).

One entry holds an option's label, explanation, matching tag words and request wording, so the form, the tag matching
and the request cannot drift apart. An input that is not set means "Let the AI decide".
"""

from dataclasses import asdict, dataclass

from .fields import STYLES


class InvalidInput(ValueError):
    """An unknown input or option, or one the style has no field for."""


@dataclass(frozen=True)
class Option:
    id: str
    label: str
    wording: str  # what the AI is asked
    help: str = ""  # shown where the label alone is not obvious
    tags: tuple[str, ...] = ()  # reference tags that mean this option, normalised
    field: str | None = None  # offered only for styles with this field


@dataclass(frozen=True)
class Input:
    id: str
    label: str
    section: str  # content | layout | look: where it goes in the request
    options: tuple[Option, ...]
    help: str = ""
    request_label: str = ""  # where the form's label would be unclear to the AI

    def option(self, option_id: str) -> Option | None:
        return next((o for o in self.options if o.id == option_id), None)


INPUTS: tuple[Input, ...] = (
    Input("mood", "Mood", "look", (
        Option("calm", "Calm", "calm. Quiet, balanced and uncluttered, with gentle transitions.",
               "Quiet and balanced, with lots of space", tags=("calm", "serene", "peaceful")),
        Option("opulent", "Opulent", "opulent. Rich and premium, with refined details and depth.",
               "Rich and luxurious", tags=("opulent", "luxury", "luxurious", "premium")),
        Option("moody", "Moody", "moody. Deep shadows and strong light-dark contrast, a little mysterious.",
               "Deep shadows, a little mysterious", tags=("moody", "dramatic")),
        Option("futuristic", "Futuristic", "futuristic. Sleek, precise and technological.",
               "Sleek and precise, like new technology", tags=("futuristic", "tech", "high-tech")),
        Option("warm", "Warm", "warm. Inviting and friendly, with soft shapes and light.",
               "Friendly and inviting, with soft shapes", tags=("warm", "cosy", "cozy")),
        Option("industrial", "Industrial", "industrial. Raw, solid and functional, with sturdy shapes.",
               "Raw and solid, like a workshop", tags=("industrial",)),
        Option("playful", "Playful", "playful. Light-hearted, with lively shapes and rhythm.",
               "Light-hearted, with lively shapes", tags=("playful", "fun")),
        Option("energetic", "Energetic", "energetic. Dynamic, with diagonals, movement and strong scale.",
               "Full of movement, with diagonals", tags=("energetic", "dynamic")),
    )),
    Input("look", "Look", "look", (
        Option("minimal", "Minimal", "minimal. Few elements, generous space, no decoration without a purpose.",
               "Few elements and lots of empty space", tags=("minimal", "minimalist", "minimalistic")),
        Option("editorial", "Editorial", "editorial. Like a magazine page, with refined type and a clear grid.",
               "Like a magazine page", tags=("editorial", "magazine")),
        Option("geometric", "Geometric", "geometric. Built from clear circles, lines and blocks.",
               "Built from circles, lines and blocks", tags=("geometric",)),
        Option("3d", "3D-like", "3D-like. Layered shapes with highlights and shadows that suggest depth.",
               "Shapes with depth, highlights and shadows", tags=("3d-like", "3d")),
    ), request_label="Visual look"),
    Input("background", "Background", "look", (
        Option("plain", "Plain", "plain. One flat colour.", "One flat colour", tags=("plain",)),
        Option("gradient", "Gradient", "gradient. A smooth blend between related tones.",
               "One colour blending softly into another", tags=("gradient",)),
        Option("glass", "Glass panels", "glass panels. Translucent, frosted panels layered behind the content.",
               "See-through, frosted panels", tags=("glass panels", "glass", "frosted glass", "glassmorphism")),
        Option("folds", "Soft folds", "soft folds. Gentle, fabric-like folds drawn with gradients.",
               "Like draped fabric", tags=("soft folds", "folds", "drapery")),
        Option("metal", "Brushed metal", "brushed metal. A fine-lined metallic sheen drawn with gradients.",
               "A metal surface with fine lines", tags=("brushed metal", "metal", "metallic")),
        Option("podium", "Podium or stage", "podium or stage. A simple platform that the product stands on.",
               "A platform for the product", tags=("podium or stage", "podium", "stage")),
        Option("landscape", "Abstract landscape", "abstract landscape. Layered, abstract horizon shapes, not a real place.",
               "Layered shapes like hills or dunes", tags=("abstract landscape", "landscape")),
    )),
    Input("light", "Light", "look", (
        Option("even", "Even", "even. Flat and uniform, without visible shadows.",
               "The same light everywhere, no shadows", tags=("even", "even light")),
        Option("glow", "Soft glow", "soft glow. A gentle halo of light behind the main element.",
               "A gentle halo behind the main element", tags=("soft glow", "glow")),
        Option("side", "Side light", "side light. Light from one side, with shadows falling to the other.",
               "Light from one side, shadow on the other", tags=("side light", "side lighting")),
        Option("spotlight", "Spotlight", "spotlight. A focused pool of light on the main element.",
               "A beam on the main element, darker around it", tags=("spotlight",)),
        Option("streak", "Light streak", "light streak. One narrow band of light across the background.",
               "One narrow band of light", tags=("light streak",)),
    )),
    Input("tone", "Tone", "look", (
        Option("follow", "Follow the brand", "follow the brand. Light or dark, whatever the brand's own background is.",
               "Light or dark, like the brand itself", tags=("follow the brand",)),
        Option("light", "Always light", "always light. The background role is light and the text role dark, for every brand.",
               "A light background, also for dark brands", tags=("always light", "light")),
        Option("dark", "Always dark", "always dark. The background role is dark and the text role light, for every brand.",
               "A dark background, also for light brands", tags=("always dark", "dark", "dark mode")),
    )),
    Input("focus", "Main focus", "content", (
        Option("product", "Product", "product. The product image is the largest and first thing seen.",
               tags=("product",), field="product_image"),
        Option("offer", "Offer", "offer. The offer is the largest and first thing seen.",
               tags=("offer",), field="offer"),
        Option("headline", "Headline", "headline. The headline is the largest and first thing seen.",
               tags=("headline",), field="headline"),
        Option("quote", "Quote", "quote. The testimonial is the largest and first thing seen.",
               "The customer's testimonial", tags=("quote", "testimonial"), field="testimonial"),
    ), help="What people should see first"),
    Input("placement", "Text placement", "layout", (
        Option("top", "Top", "top. Group the text in the upper part, with the product below it.", tags=("top",)),
        Option("centre", "Centre", "centre. Group the text around the middle, without covering the product.",
               tags=("centre", "center")),
        Option("bottom", "Bottom", "bottom. Group the text in the lower part, with the product above it.",
               tags=("bottom",)),
        Option("left", "Left", "left. Group the text on the left, in a column of about half the canvas width so it "
               "stays readable, with the product on the right.", tags=("left",)),
        Option("right", "Right", "right. Group the text on the right, in a column of about half the canvas width so it "
               "stays readable, with the product on the left.", tags=("right",)),
    )),
)
_BY_ID = {i.id: i for i in INPUTS}
_TAGS = {word: (i.id, o.id) for i in INPUTS for o in i.options for word in o.tags}


def get(input_id: str) -> Input:
    return _BY_ID[input_id]


def match_tag(tag: str) -> tuple[str, str] | None:
    """(input, option) that this reference tag means. Case and surrounding spaces do not matter."""
    return _TAGS.get(" ".join(tag.lower().split()))


def theme_hints(tags: list[str], inputs: dict[str, str]) -> list[str]:
    """The tags to send as themes: all but those whose option is chosen, which the request already states."""
    chosen = set(inputs.items())
    return [t for t in tags if match_tag(t) not in chosen]


def normalise(inputs: dict[str, str | None]) -> dict[str, str]:
    """Only what was chosen, in the form's order. Unknown names are kept at the end, for check_inputs to refuse."""
    order = {i.id: n for n, i in enumerate(INPUTS)}
    return {k: inputs[k] for k in sorted(inputs, key=lambda k: order.get(k, len(order))) if inputs[k]}


def check_inputs(inputs: dict[str, str | None], style: str) -> dict[str, str]:
    """The chosen inputs, normalised. Raises InvalidInput for what the form would not offer."""
    chosen = normalise(inputs)
    for input_id, option_id in chosen.items():
        known = _BY_ID.get(input_id)
        option = known.option(option_id) if known else None
        if option is None:
            raise InvalidInput(f"Unknown choice “{option_id}” for “{known.label if known else input_id}”.")
        if option.field and option.field not in STYLES[style]["fields"]:
            raise InvalidInput(f"“{option.label}” can't be the main focus: the style “{STYLES[style]['label']}” "
                               "doesn't have it.")
    return chosen


def for_form() -> list[dict]:
    """The registry as the form gets it. The request wording is shown there through the built request."""
    keep = ("id", "label", "help", "tags", "field")
    return [{"id": i.id, "label": i.label, "help": i.help,
             "options": [{k: v for k, v in asdict(o).items() if k in keep} for o in i.options]} for i in INPUTS]
