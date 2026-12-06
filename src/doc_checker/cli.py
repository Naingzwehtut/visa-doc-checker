"""Check documents from the terminal:

    doc-checker --visa dtv_remote_work passport.pdf statement.pdf letter.pdf
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import sys
from pathlib import Path

from .extract import Extractor, MissingCredentialsError
from .models import Severity
from .pipeline import UploadedFile, check_documents

ICONS = {Severity.BLOCKER: "✗", Severity.WARNING: "!", Severity.OK: "✓"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check Thai visa documents.")
    parser.add_argument("files", nargs="+", type=Path)
    parser.add_argument("--visa", default="dtv_remote_work")
    parser.add_argument("--json", action="store_true", help="print the full report as JSON")
    args = parser.parse_args(argv)

    uploads = [
        UploadedFile(p.name, p.read_bytes(), mimetypes.guess_type(p.name)[0]) for p in args.files
    ]
    try:
        report = check_documents(uploads, args.visa, Extractor())
    except MissingCredentialsError:
        print("No Claude credentials found. Run `ant auth login` or set ANTHROPIC_API_KEY.")
        return 2

    if args.json:
        print(json.dumps(report.model_dump(mode="json"), indent=2, ensure_ascii=False))
    else:
        print(f"\n{report.readiness.value.replace('_', ' ').upper()}  ({report.score}/100)\n")
        for f in report.findings:
            where = f"  [{f.document}]" if f.document else ""
            print(f" {ICONS[f.severity]} {f.message}{where}")
            if f.fix:
                print(f"     fix: {f.fix}")
    return 0 if report.readiness.value == "ready" else 1


if __name__ == "__main__":
    sys.exit(main())
