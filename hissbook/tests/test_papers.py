"""Papers: every animal's documents on one page, uploaded and issued."""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import func, select

from app import certificate
from app.db import session_scope
from app.enums import DocumentKind
from app.ingress import CSRF_COOKIE
from app.models import Animal, Document, Species
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}
PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


def _animal(uid: str = "PR-0444") -> int:
    with session_scope() as session:
        species = session.scalar(select(Species).where(Species.code == "python_regius"))
        assert species is not None
        animal = Animal(uid=uid, name="Bára", species_id=species.id)
        session.add(animal)
        session.flush()
        return animal.id


def test_papers_are_uploaded_listed_filtered_and_removed(
    build_client: ClientFactory, tmp_path: Path
) -> None:
    with build_client({**ENGLISH, "HERPKEEPER_MEDIA_PATH": str(tmp_path / "media")}) as client:
        animal_id = _animal()
        page = client.get("/papers").text
        token = client.cookies[CSRF_COOKIE]
        uploaded = client.post(
            "/papers/upload",
            data={"csrf_token": token, "animal_id": str(animal_id), "kind": "invoice"},
            files={"file": ("faktura.pdf", PDF, "application/pdf")},
        )
        refused = client.post(
            "/papers/upload",
            data={"csrf_token": token, "animal_id": str(animal_id), "kind": "origin"},
            files={"file": ("x.txt", b"hello", "text/plain")},
        )
        filtered = client.get("/papers?kind=origin").text
        with session_scope() as session:
            document_id = session.scalar(select(Document.id))
        removed = client.post(f"/papers/{document_id}/delete", data={"csrf_token": token})

    assert "Issue a document" in page and "PR-0444" in page
    assert "The paper is kept." in uploaded.text and "faktura.pdf" in uploaded.text
    assert "That file cannot be kept" in refused.text
    assert "faktura.pdf" not in filtered
    assert "The paper is gone." in removed.text


@pytest.mark.skipif(not certificate.fonts_available(), reason="no typeface installed")
def test_a_certificate_is_issued_shown_and_kept(
    build_client: ClientFactory, tmp_path: Path
) -> None:
    with build_client({**ENGLISH, "HERPKEEPER_MEDIA_PATH": str(tmp_path / "media")}) as client:
        animal_id = _animal("PR-0445")
        client.get("/papers")
        token = client.cookies[CSRF_COOKIE]
        shown = client.post(
            "/papers/issue",
            data={"csrf_token": token, "animal_id": str(animal_id), "what": "certificate"},
        )
        kept = client.post(
            "/papers/issue",
            data={
                "csrf_token": token,
                "animal_id": str(animal_id),
                "what": "record",
                "keep": "1",
            },
        )

    assert shown.headers["content-type"] == "application/pdf"
    assert shown.content.startswith(b"%PDF")
    assert "Issued and kept" in kept.text
    with session_scope() as session:
        assert session.scalar(select(func.count()).select_from(Document)) == 1
        assert session.scalar(select(Document.kind)) is DocumentKind.OTHER
