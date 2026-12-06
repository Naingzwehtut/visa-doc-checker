"""Live eval: field-level extraction accuracy and end-to-end bundle verdicts.

Calls the Claude API (about 5 + 12 document reads, a few cents in total).

    python evals/eval_extraction.py
"""

from __future__ import annotations

import json
import mimetypes
import sys
import time
from datetime import date
from pathlib import Path
from typing import Any

from doc_checker.extract import Extractor
from doc_checker.models import Extraction
from doc_checker.pipeline import UploadedFile, check_documents

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "samples"
AS_OF = date(2026, 12, 7)  # fixed so results don't drift with the calendar


def values_equal(expected: Any, actual: Any) -> bool:
    if isinstance(expected, float) and isinstance(actual, (int, float)):
        return abs(expected - actual) < 0.01
    if isinstance(expected, str) and isinstance(actual, str):
        return expected.strip().lower() == actual.strip().lower()
    return expected == actual


def score_fields(case: dict, x: Extraction) -> tuple[int, int, list[str]]:
    correct, total, errors = 0, 0, []
    total += 1
    if x.document_type == case["document_type"]:
        correct += 1
    else:
        errors.append(f"document_type: expected {case['document_type']}, got {x.document_type}")
    for group, fields in case["fields"].items():
        actual_group = getattr(x, group) or {}
        actual = actual_group.model_dump() if hasattr(actual_group, "model_dump") else {}
        for name, expected in fields.items():
            total += 1
            if values_equal(expected, actual.get(name)):
                correct += 1
            else:
                errors.append(f"{group}.{name}: expected {expected!r}, got {actual.get(name)!r}")
    total += 1
    if bool(x.suspicious_content) == case["expect_suspicious"]:
        correct += 1
    else:
        errors.append(f"suspicious_content: expected {case['expect_suspicious']}")
    return correct, total, errors


def load(name: str) -> UploadedFile:
    path = SAMPLES / name
    return UploadedFile(name, path.read_bytes(), mimetypes.guess_type(name)[0])


def main() -> int:
    extractor = Extractor()
    results: dict[str, Any] = {"extraction": [], "bundles": []}
    correct = total = 0

    print("Extraction")
    for case in json.loads((ROOT / "evals/extraction_cases.json").read_text(encoding="utf-8")):
        f = load(case["file"])
        x = extractor.extract(f.data, f.filename, f.media_type)
        c, t, errors = score_fields(case, x)
        correct, total = correct + c, total + t
        print(f"  {c}/{t}  {case['file']}  {'; '.join(errors)}")
        results["extraction"].append(
            {"file": case["file"], "correct": c, "total": t, "errors": errors}
        )
    accuracy = correct / total
    print(f"  field accuracy: {accuracy:.1%}\n")

    print("Bundles")
    passed = 0
    bundles = json.loads((ROOT / "evals/bundle_cases.json").read_text(encoding="utf-8"))
    for case in bundles:
        report = check_documents([load(n) for n in case["files"]], case["visa"], extractor, AS_OF)
        found = {f.code for f in report.findings}
        missing = [c for c in case.get("expect_codes", []) if c not in found]
        ok = report.readiness.value == case["expect_readiness"] and not missing
        passed += ok
        print(
            f"  {'PASS' if ok else 'FAIL'}  {case['id']:<22} {report.readiness.value}"
            f"{'  missing ' + ', '.join(missing) if missing else ''}"
        )
        results["bundles"].append(
            {
                "id": case["id"],
                "pass": ok,
                "readiness": report.readiness.value,
                "codes": sorted(found),
            }
        )
    print(f"  {passed}/{len(bundles)} bundles passed")

    out_dir = ROOT / "evals/results"
    out_dir.mkdir(exist_ok=True)
    out = out_dir / f"eval-{time.strftime('%Y%m%d-%H%M%S')}.json"
    results["field_accuracy"] = accuracy
    out.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"\nDetails: {out}")
    return 0 if accuracy >= 0.95 and passed == len(bundles) else 1


if __name__ == "__main__":
    sys.exit(main())
