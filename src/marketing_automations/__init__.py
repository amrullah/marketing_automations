def main() -> None:
    """Start the dev server: `uv run marketing-automations`."""
    import uvicorn

    uvicorn.run("marketing_automations.api.app:get_app", factory=True, host="127.0.0.1", port=8000)
