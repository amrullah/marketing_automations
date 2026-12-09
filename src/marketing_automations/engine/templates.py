from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

TEMPLATE_ID = "minimal_product"
# Portrait Instagram size. The only format in the PoC.
CANVAS_SIZE = (1080, 1350)


def render_html(templates_dir: Path, template_id: str, context: dict) -> str:
    env = Environment(
        loader=FileSystemLoader(templates_dir),
        autoescape=select_autoescape(["html"]),
        undefined=StrictUndefined,
    )
    return env.get_template(f"{template_id}/template.html").render(**context)
