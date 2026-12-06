"""Data shapes shared by extraction, checks and the API.

The extraction models double as the JSON schema Claude must fill (structured
outputs), so every field is required but nullable: the model returns null rather
than guessing when a value is not on the page.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel

DocumentType = Literal["passport", "bank_statement", "employment_letter", "other"]


class PassportFields(BaseModel):
    full_name: str | None
    nationality: str | None
    passport_number: str | None
    date_of_birth: str | None  # YYYY-MM-DD
    expiry_date: str | None  # YYYY-MM-DD


class BankStatementFields(BaseModel):
    account_holder: str | None
    bank_name: str | None
    currency: str | None  # ISO 4217 code, e.g. "EUR"
    period_start: str | None  # YYYY-MM-DD
    period_end: str | None  # YYYY-MM-DD
    closing_balance: float | None
    lowest_balance: float | None  # lowest balance shown during the period, if visible


class EmploymentLetterFields(BaseModel):
    employee_name: str | None
    employer_name: str | None
    employer_country: str | None
    job_title: str | None
    letter_date: str | None  # YYYY-MM-DD
    mentions_remote_work: bool | None
    has_signature: bool | None
    monthly_salary: float | None
    salary_currency: str | None


class Extraction(BaseModel):
    document_type: DocumentType
    legible: bool
    passport: PassportFields | None
    bank_statement: BankStatementFields | None
    employment_letter: EmploymentLetterFields | None
    # Text in the document that tries to instruct the reader, or signs of editing.
    suspicious_content: list[str]
    notes: str | None


class Severity(StrEnum):
    BLOCKER = "blocker"
    WARNING = "warning"
    OK = "ok"


class Finding(BaseModel):
    code: str
    severity: Severity
    message: str
    fix: str | None = None
    document: str | None = None


class Readiness(StrEnum):
    READY = "ready"
    NEEDS_ATTENTION = "needs_attention"
    NOT_READY = "not_ready"


class CheckedDocument(BaseModel):
    filename: str
    extraction: Extraction


class Report(BaseModel):
    visa: str
    as_of: str
    readiness: Readiness
    score: int
    findings: list[Finding]
    documents: list[CheckedDocument]
