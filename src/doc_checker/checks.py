"""Deterministic checks over extracted documents.

Every rule here is explicit and unit-tested. The model's job ends at transcription;
whether a balance is high enough or a passport valid long enough is decided here.
"""

from __future__ import annotations

import re
from datetime import date
from difflib import SequenceMatcher
from typing import Any

from .config import rates, visa_requirements
from .models import (
    CheckedDocument,
    Extraction,
    Finding,
    Readiness,
    Report,
    Severity,
)


def parse_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def add_months(d: date, months: int) -> date:
    month = d.month - 1 + months
    year = d.year + month // 12
    month = month % 12 + 1
    # Clamp the day so 31 Jan + 1 month is 28/29 Feb.
    for day in (d.day, 30, 29, 28):
        try:
            return date(year, month, day)
        except ValueError:
            continue
    raise ValueError("unreachable")


def months_between(start: date, end: date) -> float:
    return (end - start).days / 30.44


def normalize_name(name: str) -> str:
    tokens = re.findall(r"[a-z]+", name.lower())
    return " ".join(sorted(tokens))


def names_match(a: str, b: str, threshold: float = 0.85) -> bool:
    """Order-insensitive fuzzy match, so 'SOE MAYA LIN' matches 'Maya Lin Soe'."""
    na, nb = normalize_name(a), normalize_name(b)
    if not na or not nb:
        return False
    return na == nb or SequenceMatcher(None, na, nb).ratio() >= threshold


def to_thb(amount: float, currency: str | None) -> float | None:
    table = rates()
    if not currency or currency.upper() not in table:
        return None
    return amount * table[currency.upper()]


def mask_passport_number(number: str | None) -> str | None:
    if not number:
        return number
    return "*" * max(len(number) - 3, 0) + number[-3:]


class _Checker:
    def __init__(self, visa: str, as_of: date):
        self.req = visa_requirements(visa)
        self.as_of = as_of
        self.findings: list[Finding] = []

    def add(
        self,
        severity: Severity,
        code: str,
        message: str,
        fix: str | None = None,
        document: str | None = None,
    ) -> None:
        self.findings.append(
            Finding(code=code, severity=severity, message=message, fix=fix, document=document)
        )

    # -- per document -------------------------------------------------------------------

    def passport(self, name: str, doc: Extraction) -> None:
        p = doc.passport
        expiry = parse_date(p.expiry_date if p else None)
        months = self.req["passport_min_validity_months"]
        if expiry is None:
            self.add(
                Severity.BLOCKER,
                "passport.expiry_unreadable",
                "Could not read the passport expiry date.",
                "Upload a clear photo of the full data page.",
                name,
            )
        elif expiry < add_months(self.as_of, months):
            self.add(
                Severity.BLOCKER,
                "passport.validity_too_short",
                f"Passport expires {expiry}, less than {months} months from {self.as_of}.",
                "Renew your passport before applying.",
                name,
            )
        else:
            self.add(
                Severity.OK,
                "passport.validity",
                f"Passport valid until {expiry} ({months}+ months).",
                document=name,
            )

        if "min_age" in self.req:
            dob = parse_date(p.date_of_birth if p else None)
            if dob is None:
                self.add(
                    Severity.WARNING,
                    "passport.dob_unreadable",
                    "Could not read the date of birth to confirm the age requirement.",
                    document=name,
                )
            else:
                age = (self.as_of - dob).days // 365.25
                if age < self.req["min_age"]:
                    self.add(
                        Severity.BLOCKER,
                        "passport.too_young",
                        f"Applicant is {age:.0f}; this visa requires age {self.req['min_age']}+.",
                        document=name,
                    )

    def bank_statement(self, name: str, doc: Extraction) -> None:
        s = doc.bank_statement
        if s is None:
            return
        balance = s.lowest_balance if s.lowest_balance is not None else s.closing_balance
        minimum = self.req["min_balance_thb"]
        if balance is None:
            self.add(
                Severity.BLOCKER,
                "statement.balance_unreadable",
                "Could not read a balance on the bank statement.",
                "Upload the full statement including the summary page.",
                name,
            )
        else:
            thb = to_thb(balance, s.currency)
            if thb is None:
                self.add(
                    Severity.WARNING,
                    "statement.unknown_currency",
                    f"Unknown currency {s.currency!r}; could not convert to THB.",
                    "Ask your bank for a statement or letter showing the THB equivalent.",
                    name,
                )
            elif thb < minimum:
                self.add(
                    Severity.BLOCKER,
                    "statement.balance_too_low",
                    f"Balance is about {thb:,.0f} THB; {minimum:,.0f} THB is required.",
                    "Top up the account and wait for a statement that shows the full "
                    "amount for the required period.",
                    name,
                )
            else:
                close = thb < minimum * 1.05
                margin = " (close to the limit; exchange rates can push it under)" if close else ""
                self.add(
                    Severity.OK,
                    "statement.balance",
                    f"Balance is about {thb:,.0f} THB, above {minimum:,.0f} THB{margin}.",
                    document=name,
                )

        start, end = parse_date(s.period_start), parse_date(s.period_end)
        need = self.req["statement_min_months"]
        if start and end:
            if months_between(start, end) < need - 0.25:
                self.add(
                    Severity.BLOCKER,
                    "statement.period_too_short",
                    f"Statement covers {start} to {end}; {need} months are required.",
                    f"Download a statement covering the last {need} months.",
                    name,
                )
            max_age = self.req["statement_max_age_days"]
            if (self.as_of - end).days > max_age:
                self.add(
                    Severity.WARNING,
                    "statement.outdated",
                    f"Statement ends {end}, more than {max_age} days ago.",
                    "Get a fresh statement shortly before you apply.",
                    name,
                )
        else:
            self.add(
                Severity.WARNING,
                "statement.period_unreadable",
                "Could not read the statement period.",
                document=name,
            )

    def employment_letter(self, name: str, doc: Extraction) -> None:
        e = doc.employment_letter
        if e is None:
            return
        if self.req.get("employer_must_be_outside_thailand"):
            country = (e.employer_country or "").strip().lower()
            if country in {"thailand", "th"}:
                self.add(
                    Severity.BLOCKER,
                    "letter.thai_employer",
                    "Employer is in Thailand; DTV remote work must be for employers "
                    "outside Thailand.",
                    "Working for a Thai employer needs a Non-B visa and work permit.",
                    name,
                )
            elif not country:
                self.add(
                    Severity.WARNING,
                    "letter.employer_country_missing",
                    "The letter does not show where the employer is based.",
                    "Ask for a letter on company letterhead with its address.",
                    name,
                )
        if e.mentions_remote_work is False:
            self.add(
                Severity.WARNING,
                "letter.no_remote_work",
                "The letter does not say you may work remotely from abroad.",
                "Ask your employer to state that you work remotely.",
                name,
            )
        if e.has_signature is False:
            self.add(
                Severity.WARNING,
                "letter.unsigned",
                "The letter is not signed.",
                "Get a signed copy from HR or your manager.",
                name,
            )
        letter_date = parse_date(e.letter_date)
        max_age = self.req.get("employment_letter_max_age_days", 90)
        if letter_date and (self.as_of - letter_date).days > max_age:
            self.add(
                Severity.WARNING,
                "letter.outdated",
                f"Letter is dated {letter_date}, more than {max_age} days ago.",
                "Ask for a newly dated letter.",
                name,
            )

    # -- across documents ---------------------------------------------------------------

    def cross_checks(self, docs: list[CheckedDocument]) -> None:
        present = {d.extraction.document_type for d in docs}
        for required in self.req["required_documents"]:
            if required not in present:
                self.add(
                    Severity.BLOCKER,
                    f"missing.{required}",
                    f"No {required.replace('_', ' ')} uploaded.",
                    f"Upload your {required.replace('_', ' ')}.",
                )

        passport_name = next(
            (
                d.extraction.passport.full_name
                for d in docs
                if d.extraction.passport and d.extraction.passport.full_name
            ),
            None,
        )
        if not passport_name:
            return
        others: list[tuple[str, str | None]] = []
        for d in docs:
            x = d.extraction
            if x.bank_statement:
                others.append((d.filename, x.bank_statement.account_holder))
            if x.employment_letter:
                others.append((d.filename, x.employment_letter.employee_name))
        for filename, other in others:
            if other and not names_match(passport_name, other):
                self.add(
                    Severity.WARNING,
                    "names.mismatch",
                    f"Name {other!r} does not match the passport name {passport_name!r}.",
                    "Use documents in your own name, or explain the difference "
                    "(for example a joint account).",
                    filename,
                )


def _score(findings: list[Finding]) -> tuple[Readiness, int]:
    blockers = sum(f.severity is Severity.BLOCKER for f in findings)
    warnings = sum(f.severity is Severity.WARNING for f in findings)
    score = max(0, 100 - 35 * blockers - 10 * warnings)
    if blockers:
        return Readiness.NOT_READY, score
    if warnings:
        return Readiness.NEEDS_ATTENTION, score
    return Readiness.READY, score


def build_report(visa: str, docs: list[CheckedDocument], as_of: date | None = None) -> Report:
    as_of = as_of or date.today()
    checker = _Checker(visa, as_of)
    for d in docs:
        x = d.extraction
        if not x.legible:
            checker.add(
                Severity.BLOCKER,
                "document.illegible",
                "This document is too hard to read.",
                "Rescan it in good light, flat, with all corners visible.",
                d.filename,
            )
            continue
        if x.suspicious_content:
            checker.add(
                Severity.WARNING,
                "document.needs_review",
                "Flagged for human review: " + "; ".join(x.suspicious_content[:3]),
                "A specialist should look at this document before you submit it.",
                d.filename,
            )
        if x.document_type == "passport":
            checker.passport(d.filename, x)
        elif x.document_type == "bank_statement":
            checker.bank_statement(d.filename, x)
        elif x.document_type == "employment_letter":
            checker.employment_letter(d.filename, x)
        else:
            checker.add(
                Severity.WARNING,
                "document.unrecognized",
                "This file is not a passport, bank statement or employment letter.",
                document=d.filename,
            )
    checker.cross_checks(docs)

    order = {Severity.BLOCKER: 0, Severity.WARNING: 1, Severity.OK: 2}
    findings = sorted(checker.findings, key=lambda f: order[f.severity])
    readiness, score = _score(findings)
    return Report(
        visa=visa,
        as_of=as_of.isoformat(),
        readiness=readiness,
        score=score,
        findings=findings,
        documents=[redact(d) for d in docs],
    )


def redact(doc: CheckedDocument) -> CheckedDocument:
    """Mask the passport number before anything leaves the server."""
    x = doc.extraction
    if x.passport and x.passport.passport_number:
        masked = x.passport.model_copy(
            update={"passport_number": mask_passport_number(x.passport.passport_number)}
        )
        x = x.model_copy(update={"passport": masked})
    return CheckedDocument(filename=doc.filename, extraction=x)


def summarize(report: Report) -> dict[str, Any]:
    counts = {s.value: 0 for s in Severity}
    for f in report.findings:
        counts[f.severity.value] += 1
    return {"readiness": report.readiness.value, "score": report.score, **counts}
