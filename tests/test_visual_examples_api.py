"""Acceptance tests: explanations for the guided inputs and the Style guide route."""

EXPLANATIONS = {
    "mood": {
        "calm": "Quiet and balanced, with lots of space",
        "opulent": "Rich and luxurious",
        "moody": "Deep shadows, a little mysterious",
        "futuristic": "Sleek and precise, like new technology",
        "warm": "Friendly and inviting, with soft shapes",
        "industrial": "Raw and solid, like a workshop",
        "playful": "Light-hearted, with lively shapes",
        "energetic": "Full of movement, with diagonals",
    },
    "look": {
        "minimal": "Few elements and lots of empty space",
        "editorial": "Like a magazine page",
        "geometric": "Built from circles, lines and blocks",
        "3d": "Shapes with depth, highlights and shadows",
    },
    "background": {
        "plain": "One flat colour",
        "gradient": "One colour blending softly into another",
        "glass": "See-through, frosted panels",
        "folds": "Like draped fabric",
        "metal": "A metal surface with fine lines",
        "podium": "A platform for the product",
        "landscape": "Layered shapes like hills or dunes",
    },
    "light": {
        "even": "The same light everywhere, no shadows",
        "glow": "A gentle halo behind the main element",
        "side": "Light from one side, shadow on the other",
        "spotlight": "A beam on the main element, darker around it",
        "streak": "One narrow band of light",
    },
    "tone": {
        "follow": "Light or dark, like the brand itself",
        "light": "A light background, also for dark brands",
        "dark": "A dark background, also for light brands",
    },
}


def test_ac1_every_option_of_the_five_inputs_has_its_explanation(client):
    inputs = {i["id"]: i for i in client.get("/api/builder/meta").json()["guided_inputs"]}
    for input_id, expected in EXPLANATIONS.items():
        assert {o["id"]: o["help"] for o in inputs[input_id]["options"]} == expected, input_id


def test_task3_the_style_guide_is_served_and_is_not_in_the_menu(client):
    res = client.get("/style-guide")
    assert res.status_code == 200
    assert 'class="topnav"' in res.text
    assert 'class="active"' not in res.text
    for path in ("/", "/builder", "/brands", "/references", "/settings"):
        assert "/style-guide" not in client.get(path).text, path
