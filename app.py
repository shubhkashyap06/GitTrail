"""Entry point for Vercel, and for `uvicorn app:app` on your own computer."""
from gittrail.web import app

__all__ = ["app"]
