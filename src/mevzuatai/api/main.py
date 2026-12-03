"""FastAPI application."""

from __future__ import annotations

from fastapi import FastAPI

from mevzuatai import __version__

app = FastAPI(title="MevzuatAI API", version=__version__)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}
