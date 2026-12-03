"""ASGI entry point: ``uvicorn quantara.asgi:app``."""

from quantara.api.app import create_app

app = create_app()
