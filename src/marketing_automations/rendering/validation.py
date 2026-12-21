from pathlib import Path

from PIL import Image

from .renderer import RenderReport


def validate_render(report: RenderReport, png_path: Path, expected_size: tuple[int, int]) -> list[str]:
    """Return a list of human-readable problems. Empty list = render passed."""
    issues: list[str] = []

    with Image.open(png_path) as img:
        if img.size != expected_size:
            issues.append(
                f"Output is {img.size[0]}x{img.size[1]}, expected {expected_size[0]}x{expected_size[1]}"
            )

    for result in report.fit:
        if not result.fits:
            issues.append(f"Text for '{result.name}' does not fit even at the minimum font size")

    for image in report.images:
        if not image["ok"]:
            issues.append(f"Image failed to load: {image['src']}")

    for font in report.fonts:
        if font["status"] == "error":
            issues.append(f"Font failed to load: {font['family']}")

    return issues
