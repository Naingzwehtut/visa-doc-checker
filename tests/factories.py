"""Builders for extraction objects and a fake Claude client (no network in tests)."""

from types import SimpleNamespace

from doc_checker.models import (
    BankStatementFields,
    EmploymentLetterFields,
    Extraction,
    PassportFields,
)


def passport(**kw) -> Extraction:
    fields = dict(
        full_name="MAYA LIN SOE",
        nationality="MMR",
        passport_number="MD1234567",
        date_of_birth="1994-03-12",
        expiry_date="2030-05-01",
    )
    fields.update(kw)
    return Extraction(
        document_type="passport",
        legible=True,
        passport=PassportFields(**fields),
        bank_statement=None,
        employment_letter=None,
        suspicious_content=[],
        notes=None,
    )


def statement(**kw) -> Extraction:
    fields = dict(
        account_holder="Maya Lin Soe",
        bank_name="Example Bank",
        currency="EUR",
        period_start="2026-09-01",
        period_end="2026-11-30",
        closing_balance=15000.0,
        lowest_balance=14200.0,
    )
    fields.update(kw)
    return Extraction(
        document_type="bank_statement",
        legible=True,
        passport=None,
        bank_statement=BankStatementFields(**fields),
        employment_letter=None,
        suspicious_content=[],
        notes=None,
    )


def letter(**kw) -> Extraction:
    fields = dict(
        employee_name="Maya Lin Soe",
        employer_name="Northwind Software GmbH",
        employer_country="Germany",
        job_title="Software Engineer",
        letter_date="2026-11-20",
        mentions_remote_work=True,
        has_signature=True,
        monthly_salary=5200.0,
        salary_currency="EUR",
    )
    fields.update(kw)
    return Extraction(
        document_type="employment_letter",
        legible=True,
        passport=None,
        bank_statement=None,
        employment_letter=EmploymentLetterFields(**fields),
        suspicious_content=[],
        notes=None,
    )


class FakeClient:
    """Mimics client.beta.messages.parse, returning scripted results."""

    def __init__(self, outputs):
        self._outputs = list(outputs)
        self.calls = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(parse=self._parse))

    def _parse(self, **kwargs):
        self.calls.append(kwargs)
        out = self._outputs.pop(0)
        if isinstance(out, Exception):
            raise out
        if isinstance(out, SimpleNamespace):
            return out
        return SimpleNamespace(parsed_output=out, stop_reason="end_turn")
