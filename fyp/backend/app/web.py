"""One address for everything (used when the project is hosted online).

    /api/...   the FastAPI backend (same routes as when it runs alone on port 8000)
    anything else   the built React site (frontend/dist), with the usual single-page fallback

Run it with:  uvicorn app.web:site --host 0.0.0.0 --port 7860
For local development keep using app.main:app and the Vite dev server as before.
"""
import os

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from .main import app as api

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DIST = os.getenv("FRONTEND_DIST", os.path.join(_ROOT, "frontend", "dist"))


class SinglePageFiles(StaticFiles):
    """Serve files from the build; unknown paths (for example /coordinator/panels) get index.html so React Router can handle them."""

    async def get_response(self, path, scope):
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as exc:
            if exc.status_code == 404:
                return await super().get_response("index.html", scope)
            raise


site = FastAPI(title="FYP Management System", docs_url=None, redoc_url=None, openapi_url=None)
site.mount("/api", api)
if os.path.isdir(DIST):
    site.mount("/", SinglePageFiles(directory=DIST, html=True), name="web")
