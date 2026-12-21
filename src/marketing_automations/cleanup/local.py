"""The main method: rembg with BiRefNet-lite on this machine (ADR 0010 #4, #6)."""

import gc
import threading
from pathlib import Path

from PIL import Image

from .removers import RemoverUnavailable

# Always named: rembg's own default model is RMBG-2.0, which is not licensed for commercial use.
MODEL = "birefnet-general-lite"
SETUP_COMMAND = "uv run python scripts/fetch_cleanup_model.py"


def _session_class():
    from rembg.sessions.birefnet_general_lite import BiRefNetSessionGeneralLite  # slow import, only when needed
    return BiRefNetSessionGeneralLite


def model_file() -> Path | None:
    """The downloaded model, or None. Never downloads."""
    found = _session_class().resolve_existing(f"{MODEL}.onnx")
    return Path(found) if found else None


def download_model() -> Path:
    """Fetch the model (224 MB) unless it is already there. Only the setup command calls this."""
    return Path(_session_class().download_models())


def _new_session(name: str, sess_opts):
    import rembg
    return rembg.new_session(name, sess_opts=sess_opts)


def _run(image: Image.Image, session) -> Image.Image:
    import rembg
    return rembg.remove(image, session=session)


class LocalRemover:
    key, label, note = "main", "Main (backend)", None

    def __init__(self) -> None:
        self._one_at_a_time = threading.Lock()  # a run needs 5.5-10 GB

    def unavailable_reason(self) -> str | None:
        if model_file():
            return None
        return f"The background removal model is not installed yet. Run this once: {SETUP_COMMAND}"

    def remove(self, image: Image.Image) -> Image.Image:
        with self._one_at_a_time:
            if reason := self.unavailable_reason():  # loading a missing model would download it
                raise RemoverUnavailable(reason)
            from onnxruntime import SessionOptions

            options = SessionOptions()
            options.enable_cpu_mem_arena = False  # otherwise most of the memory stays held after a run
            session = _new_session(MODEL, sess_opts=options)
            try:
                return _run(image, session)
            finally:
                del session
                gc.collect()
