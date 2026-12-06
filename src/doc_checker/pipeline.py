"""Runs extraction for several files in parallel, then builds the report."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date

from .checks import build_report
from .extract import ExtractionError, Extractor, MissingCredentialsError
from .models import CheckedDocument, Finding, Readiness, Report, Severity


@dataclass
class UploadedFile:
    filename: str
    data: bytes
    media_type: str | None = None


def check_documents(
    files: list[UploadedFile],
    visa: str,
    extractor: Extractor,
    as_of: date | None = None,
    max_workers: int = 4,
) -> Report:
    def run(f: UploadedFile) -> CheckedDocument | Finding:
        try:
            return CheckedDocument(
                filename=f.filename, extraction=extractor.extract(f.data, f.filename, f.media_type)
            )
        except MissingCredentialsError:
            raise
        except ExtractionError as e:
            return Finding(
                code="document.extraction_failed",
                severity=Severity.BLOCKER,
                message=str(e),
                fix="Try a clearer scan or a PDF export.",
                document=f.filename,
            )

    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        results = list(pool.map(run, files))

    docs = [r for r in results if isinstance(r, CheckedDocument)]
    failures = [r for r in results if isinstance(r, Finding)]
    report = build_report(visa, docs, as_of)
    if failures:
        report = report.model_copy(update={"findings": failures + report.findings})
        report = report.model_copy(
            update={
                "readiness": Readiness.NOT_READY,
                "score": max(0, report.score - 35 * len(failures)),
            }
        )
    return report
