"""Download the background removal model (BiRefNet-lite, MIT, 224 MB) used by image cleanup (ADR 0010 #6).

Run once:  uv run python scripts/fetch_cleanup_model.py
It is stored in rembg's own folder (~/.rembg by default). Running it again does nothing.
"""

from marketing_automations.cleanup.local import download_model

if __name__ == "__main__":
    print("Model ready:", download_model())
