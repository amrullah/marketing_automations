"""Fixed field catalog (ADR 0002 #6). The AI cannot invent new kinds of field."""

from dataclasses import dataclass


@dataclass(frozen=True)
class FieldDef:
    key: str
    label: str
    kind: str  # "text" | "image" | "rating"
    max_chars: int  # catalog ceiling; a template may set a lower value
    default_max: int
    sample_short: str = ""
    sample_long: str = ""


def _t(key, label, ceiling, default, short, long):
    return FieldDef(key, label, "text", ceiling, default, short, long)


CATALOG: dict[str, FieldDef] = {
    f.key: f
    for f in [
        _t("headline", "Headline", 80, 60, "Slow-made. Built to last.",
           "Crafted by hand, designed to carry your story for decades to come"),
        _t("sub_headline", "Sub-headline", 120, 90, "Full-grain leather, hand finished",
           "Full-grain leather, hand-stitched in small batches and finished with natural oils by our makers"),
        _t("offer", "Offer", 60, 40, "20% off", "Spring sale: 20% off everything, today only"),
        _t("promo_code", "Promo code", 20, 14, "SPRING20", "WELCOME-SPRING-20"),
        _t("cta", "Call to action", 24, 20, "Shop now", "Shop the collection"),
        _t("testimonial", "Testimonial", 160, 120, "Best purchase I made all year.",
           "I have carried it every day for two years and it only looks better with age. Truly worth every penny."),
        _t("customer_name", "Customer name", 40, 28, "Sara M.", "Alexandra Montgomery-Reyes"),
        FieldDef("star_rating", "Star rating", "rating", 1, 1, "5", "5"),
        _t("benefit_1", "Benefit 1", 60, 40, "Lasts a lifetime", "Hand-stitched and built to last a lifetime"),
        _t("benefit_2", "Benefit 2", 60, 40, "Free shipping", "Free shipping and returns on all orders"),
        _t("benefit_3", "Benefit 3", 60, 40, "Ethically sourced", "Ethically sourced from small family tanneries"),
        _t("benefit_4", "Benefit 4", 60, 40, "30-day returns", "No-questions 30-day returns, always"),
        FieldDef("product_image", "Product image", "image", 0, 0),
    ]
}

TEXT_FIELDS = tuple(k for k, f in CATALOG.items() if f.kind in ("text", "rating"))
SLOT_NAMES = tuple(CATALOG) + ("logo",)

# Style -> (fields typically used, benefit count)
STYLES: dict[str, dict] = {
    "minimal_product": {"label": "Minimal product showcase", "fields": ["product_image", "headline", "offer", "cta"]},
    "product_benefits": {"label": "Product benefits", "fields": ["product_image", "headline", "benefit_1", "benefit_2", "benefit_3", "cta"]},
    "social_proof": {"label": "Social proof", "fields": ["product_image", "testimonial", "customer_name", "star_rating", "cta"]},
    "offer_sale": {"label": "Offer / sale", "fields": ["product_image", "offer", "promo_code", "cta"]},
    "bold_typography": {"label": "Bold typography", "fields": ["headline", "sub_headline", "cta", "product_image"]},
}


def star_glyphs(rating: int) -> str:
    rating = max(1, min(5, int(rating)))
    return "★" * rating + "☆" * (5 - rating)


def clamp_max_chars(key: str, requested: int | None) -> int:
    f = CATALOG[key]
    if requested is None:
        return f.default_max
    return max(1, min(requested, f.max_chars))


def sample_text(key: str, mode: str, max_chars: int) -> str:
    """Sample text for the stress test: short, long, or exactly max length (padded/cut realistic text)."""
    f = CATALOG[key]
    if f.kind == "rating":
        return "5"
    if mode == "short":
        return f.sample_short[:max_chars]
    if mode == "long":
        return f.sample_long[:max_chars]
    if mode == "max":
        text = f.sample_long
        while len(text) < max_chars:
            text += " " + f.sample_long
        return text[:max_chars].rstrip() if len(text) > max_chars and text[max_chars - 1] != " " else text[:max_chars]
    raise ValueError(f"Unknown sample mode {mode!r}")
