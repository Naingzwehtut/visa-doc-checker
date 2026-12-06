import base64
from types import SimpleNamespace

import pytest

from doc_checker.config import Settings
from doc_checker.extract import (
    ExtractionError,
    Extractor,
    MissingCredentialsError,
    content_block,
    detect_media_type,
)
from doc_checker.models import Extraction

from .factories import FakeClient, passport


@pytest.mark.parametrize(
    ("name", "declared", "expected"),
    [
        ("scan.PNG", None, "image/png"),
        ("photo.jpg", None, "image/jpeg"),
        ("x.bin", "image/jpg", "image/jpeg"),
        ("statement.pdf", "application/octet-stream", "application/pdf"),
        ("notes.txt", "text/plain; charset=utf-8", "text/plain"),
    ],
)
def test_detect_media_type(name, declared, expected):
    assert detect_media_type(name, declared) == expected


def test_detect_media_type_rejects_unsupported():
    with pytest.raises(ExtractionError):
        detect_media_type("malware.exe", "application/x-msdownload")


def test_image_block_is_base64():
    block = content_block(b"\x89PNG", "image/png")
    assert block["type"] == "image"
    assert base64.b64decode(block["source"]["data"]) == b"\x89PNG"


def test_pdf_block_is_document():
    block = content_block(b"%PDF-1.4", "application/pdf")
    assert block["type"] == "document"
    assert block["source"]["media_type"] == "application/pdf"


def test_text_block_is_plain_text_document():
    block = content_block("Name: Maya".encode(), "text/plain")
    assert block["source"] == {"type": "text", "media_type": "text/plain", "data": "Name: Maya"}


def test_extract_returns_parsed_output_and_sends_schema():
    fake = FakeClient([passport()])
    result = Extractor(client=fake, settings=Settings()).extract(b"%PDF", "passport.pdf")
    assert result.passport.full_name == "MAYA LIN SOE"
    call = fake.calls[0]
    assert call["output_format"] is Extraction
    assert call["model"] == "claude-opus-5-5"
    assert call["fallbacks"] == "default"
    assert call["messages"][0]["content"][0]["type"] == "document"


@pytest.mark.parametrize("stop", ["refusal", "max_tokens"])
def test_bad_stop_reasons_raise(stop):
    fake = FakeClient([SimpleNamespace(parsed_output=None, stop_reason=stop)])
    with pytest.raises(ExtractionError):
        Extractor(client=fake, settings=Settings()).extract(b"x", "a.txt")


def test_unparsed_output_raises():
    fake = FakeClient([SimpleNamespace(parsed_output=None, stop_reason="end_turn")])
    with pytest.raises(ExtractionError, match="parse"):
        Extractor(client=fake, settings=Settings()).extract(b"x", "a.txt")


def test_missing_credentials_is_reported():
    fake = FakeClient([TypeError("Could not resolve authentication method")])
    with pytest.raises(MissingCredentialsError):
        Extractor(client=fake, settings=Settings()).extract(b"x", "a.txt")


def test_other_type_errors_propagate():
    fake = FakeClient([TypeError("unexpected keyword")])
    with pytest.raises(TypeError):
        Extractor(client=fake, settings=Settings()).extract(b"x", "a.txt")
