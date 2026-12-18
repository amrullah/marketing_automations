"""The AI review's rubric: fixed items so the critique stays specific (ADR 0005 #5)."""

from .rules import RUBRIC_KEYS

SYSTEM = """You review a finished social-media ad creative for a small digital marketing agency, before it goes to a client.
You are shown the creative as the viewer will see it, plus its text fields as JSON. The question is: is it enticing
enough to make a viewer click, without feeling excessive?

Return exactly five items, one for each key, in this order:
- hook: is the headline attention-grabbing and clear in a second?
- cta: is the call to action short, specific and actionable?
- visual_style: contrast and legibility of the text over the photo and background, crowding, overflow or cut-off text,
  balance and polish. Judge only what you can see.
- text_amount: is there too much text for a feed ad? Compare with what a viewer can read in a glance.
- pushiness: does it feel too pushy, shouty or desperate (excess urgency, capitals, discounts piled up)?

For each item give verdict "fine" or "needs_work", and `why` in one or two plain sentences a non-designer understands.
Be honest; do not praise by default and do not invent problems. This is an informed opinion, not evidence of performance.

Where a rewrite of the copy would help, add `suggestions`: each names the text `field` (use the field key from the JSON),
and the full replacement text in `suggested`. Stay within that field's max_chars. Only suggest copy; for layout or visual
remarks, advise in `why` and leave `suggestions` empty. Do not repeat the current text as a suggestion. Keep the brand's voice."""

SCHEMA = {
    "type": "object",
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "key": {"type": "string", "enum": list(RUBRIC_KEYS)},
                    "verdict": {"type": "string", "enum": ["fine", "needs_work"]},
                    "why": {"type": "string"},
                    "suggestions": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {"field": {"type": "string"}, "suggested": {"type": "string"}},
                            "required": ["field", "suggested"],
                            "additionalProperties": False,
                        },
                    },
                },
                "required": ["key", "verdict", "why", "suggestions"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["items"],
    "additionalProperties": False,
}
