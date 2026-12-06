import pytest
from fastapi.testclient import TestClient

from doc_checker.api import create_app
from doc_checker.config import Settings
from doc_checker.extract import Extractor

from .factories import FakeClient, passport, statement


@pytest.fixture
def make_client():
    def _make(outputs, **settings):
        ex = Extractor(client=FakeClient(outputs), settings=Settings())
        return TestClient(create_app(extractor=ex, settings=Settings(**settings)))

    return _make


def test_health(make_client):
    assert make_client([]).get("/api/health").json()["status"] == "ok"


def test_visas(make_client):
    body = make_client([]).get("/api/visas").json()
    assert "dtv_remote_work" in body["visas"]


def test_check_returns_report(make_client):
    client = make_client([passport(), statement()])
    r = client.post(
        "/api/check",
        data={"visa": "retirement_oa", "as_of": "2026-12-07"},
        files=[
            ("files", ("passport.png", b"\x89PNG", "image/png")),
            ("files", ("statement.pdf", b"%PDF", "application/pdf")),
        ],
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["visa"] == "retirement_oa"
    assert body["as_of"] == "2026-12-07"
    numbers = [
        d["extraction"]["passport"] for d in body["documents"] if d["extraction"]["passport"]
    ]
    assert numbers[0]["passport_number"].startswith("***")


def test_unknown_visa_rejected(make_client):
    r = make_client([]).post(
        "/api/check", data={"visa": "nope"}, files=[("files", ("a.txt", b"x", "text/plain"))]
    )
    assert r.status_code == 422


def test_too_many_files(make_client):
    files = [("files", (f"{i}.txt", b"x", "text/plain")) for i in range(3)]
    r = make_client([], max_files=2).post("/api/check", files=files)
    assert r.status_code == 413


def test_file_too_large(make_client):
    big = b"x" * (1024 * 1024 + 1)
    r = make_client([], max_file_mb=1).post(
        "/api/check", files=[("files", ("big.txt", big, "text/plain"))]
    )
    assert r.status_code == 413


def test_missing_credentials_is_503(make_client):
    client = make_client([TypeError("Could not resolve authentication method")])
    r = client.post("/api/check", files=[("files", ("a.txt", b"x", "text/plain"))])
    assert r.status_code == 503


def test_index(make_client):
    assert "Visa Document Checker" in make_client([]).get("/").text
