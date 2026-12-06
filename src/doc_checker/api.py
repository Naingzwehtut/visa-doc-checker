"""HTTP API and web UI.  Run:  uvicorn doc_checker.api:app --reload

Uploaded files are processed in memory and never written to disk.
"""

from __future__ import annotations

import logging
from datetime import date
from pathlib import Path
from typing import Annotated, Any

import anthropic
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import __version__
from .config import Settings, requirements
from .extract import Extractor, MissingCredentialsError
from .models import Report
from .pipeline import UploadedFile, check_documents

log = logging.getLogger(__name__)
STATIC_DIR = Path(__file__).parent / "static"


def create_app(extractor: Extractor | None = None, settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    app = FastAPI(title="Visa Document Checker", version=__version__)
    state: dict[str, Extractor | None] = {"extractor": extractor}

    def get_extractor() -> Extractor:
        if state["extractor"] is None:
            state["extractor"] = Extractor(settings=settings)
        return state["extractor"]

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    @app.get("/api/visas")
    def visas() -> dict[str, Any]:
        req = requirements()
        return {
            "disclaimer": req["disclaimer"],
            "visas": {k: {"name": v["name"], "required_documents": v["required_documents"]}
                      for k, v in req["visas"].items()},
        }  # fmt: skip

    @app.post("/api/check", response_model=Report)
    async def check(
        files: Annotated[list[UploadFile], File(description="Passport, statement, letter")],
        visa: Annotated[str, Form()] = "dtv_remote_work",
        as_of: Annotated[date | None, Form()] = None,
    ) -> Report:
        if visa not in requirements()["visas"]:
            raise HTTPException(422, f"Unknown visa {visa!r}")
        if not files:
            raise HTTPException(422, "Upload at least one file.")
        if len(files) > settings.max_files:
            raise HTTPException(413, f"Upload at most {settings.max_files} files.")

        limit = int(settings.max_file_mb * 1024 * 1024)
        uploads = []
        for f in files:
            data = await f.read(limit + 1)
            if len(data) > limit:
                raise HTTPException(413, f"{f.filename} is larger than {settings.max_file_mb} MB.")
            uploads.append(UploadedFile(f.filename or "upload", data, f.content_type))

        try:
            return check_documents(uploads, visa, get_extractor(), as_of)
        except (MissingCredentialsError, anthropic.AuthenticationError) as e:
            raise HTTPException(503, "The AI service is not configured on this server.") from e
        except anthropic.RateLimitError as e:
            raise HTTPException(429, "Too many requests right now. Please try again.") from e
        except anthropic.APIConnectionError as e:
            raise HTTPException(502, "Could not reach the AI service.") from e
        except anthropic.APIStatusError as e:
            log.exception("Claude API error")
            raise HTTPException(502, "The AI service returned an error.") from e

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    return app


app = create_app()
