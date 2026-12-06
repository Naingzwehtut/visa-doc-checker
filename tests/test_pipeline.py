from datetime import date

import pytest

from doc_checker.config import Settings
from doc_checker.extract import ExtractionError, Extractor, MissingCredentialsError
from doc_checker.models import Readiness
from doc_checker.pipeline import UploadedFile, check_documents

from .factories import FakeClient, letter, passport, statement

AS_OF = date(2026, 12, 7)
FILES = [UploadedFile("p.pdf", b"1"), UploadedFile("s.pdf", b"2"), UploadedFile("l.pdf", b"3")]


class OrderedFake(FakeClient):
    """Returns the extraction that matches each file, whatever order threads run in."""

    def __init__(self, by_name):
        super().__init__([])
        self.by_name = by_name

    def _parse(self, **kwargs):
        from types import SimpleNamespace

        text = kwargs["messages"][0]["content"][1]["text"]
        name = text.split("File name: ")[1].split(".")[0] + ".pdf"
        out = self.by_name[name]
        if isinstance(out, Exception):
            raise out
        return SimpleNamespace(parsed_output=out, stop_reason="end_turn")


def extractor(by_name):
    return Extractor(client=OrderedFake(by_name), settings=Settings())


def test_full_bundle_ready():
    ex = extractor({"p.pdf": passport(), "s.pdf": statement(), "l.pdf": letter()})
    report = check_documents(FILES, "dtv_remote_work", ex, AS_OF)
    assert report.readiness is Readiness.READY
    assert [d.filename for d in report.documents] == ["p.pdf", "s.pdf", "l.pdf"]


def test_failed_extraction_becomes_blocker():
    ex = extractor({"p.pdf": passport(), "s.pdf": ExtractionError("declined"), "l.pdf": letter()})
    report = check_documents(FILES, "dtv_remote_work", ex, AS_OF)
    assert report.readiness is Readiness.NOT_READY
    assert report.findings[0].code == "document.extraction_failed"


def test_missing_credentials_propagates():
    ex = extractor(
        {"p.pdf": MissingCredentialsError("no key"), "s.pdf": statement(), "l.pdf": letter()}
    )
    with pytest.raises(MissingCredentialsError):
        check_documents(FILES, "dtv_remote_work", ex, AS_OF)
