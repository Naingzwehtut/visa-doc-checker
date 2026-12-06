"""Settings and reference data (visa requirements, currency rates)."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

DATA_DIR = Path(__file__).parent / "data"


@dataclass(frozen=True)
class Settings:
    model: str = "claude-opus-5-5"
    max_tokens: int = 16000
    max_files: int = 6
    max_file_mb: float = 10.0

    @classmethod
    def from_env(cls) -> Settings:
        return cls(
            model=os.getenv("DOC_CHECKER_MODEL", cls.model),
            max_tokens=int(os.getenv("DOC_CHECKER_MAX_TOKENS", cls.max_tokens)),
            max_files=int(os.getenv("DOC_CHECKER_MAX_FILES", cls.max_files)),
            max_file_mb=float(os.getenv("DOC_CHECKER_MAX_FILE_MB", cls.max_file_mb)),
        )


@lru_cache
def requirements() -> dict[str, Any]:
    return json.loads((DATA_DIR / "requirements.json").read_text(encoding="utf-8"))


@lru_cache
def rates() -> dict[str, float]:
    raw = json.loads((DATA_DIR / "rates.json").read_text(encoding="utf-8"))
    return raw["thb_per_unit"]


def visa_requirements(visa: str) -> dict[str, Any]:
    visas = requirements()["visas"]
    if visa not in visas:
        raise KeyError(f"Unknown visa {visa!r}. Choose one of: {', '.join(visas)}")
    return visas[visa]
