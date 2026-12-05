"""Papers: every document of every animal in one place, and the ones issued here.

The files a keeper uploads against an animal - a proof of origin from the
breeder it came from, an invoice, a CITES paper - are listed here across the
whole collection, beside the documents the add-on issues itself: the
certificate of origin and genetics and the animal's record card. An issued
document is made on the spot from the records; kept, it is stored against the
animal like an upload, so it is in the list with the day it was issued.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from typing import Final

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app import animals as animal_service
from app import branding, certificate, media, pedigree, record_sheet
from app.enums import AnimalStatus, DocumentKind
from app.models import Animal, Document, Species
from app.morphs import compose_morph_name, load_naming
from app.settings import get_settings

PAGE: Final[int] = 200


class Issued(StrEnum):
    """What the add-on can issue for an animal."""

    CERTIFICATE = "certificate"
    RECORD = "record"


# What an issued document is kept as among the animal's papers.
KEPT_AS: Final[dict[Issued, DocumentKind]] = {
    Issued.CERTIFICATE: DocumentKind.ORIGIN,
    Issued.RECORD: DocumentKind.OTHER,
}


@dataclass(frozen=True)
class Paper:
    """One document as the list shows it."""

    document: Document
    animal: Animal | None
    present: bool


def listed(
    session: Session,
    *,
    kind: DocumentKind | None = None,
    query: str = "",
    limit: int = PAGE,
) -> list[Paper]:
    """Return the papers of the whole collection, newest first; photos are not papers."""
    statement = (
        select(Document, Animal)
        .join(Animal, Animal.id == Document.animal_id)
        .where(Document.kind != DocumentKind.PHOTO)
        .order_by(Document.created_at.desc(), Document.id.desc())
        .limit(limit)
    )
    if kind is not None and kind is not DocumentKind.PHOTO:
        statement = statement.where(Document.kind == kind)
    text = query.strip()
    if text:
        pattern = f"%{text}%"
        statement = statement.where(
            or_(
                Animal.uid.ilike(pattern),
                Animal.name.ilike(pattern),
                Document.original_name.ilike(pattern),
            )
        )
    return [
        Paper(document=document, animal=animal, present=media.present(document))
        for document, animal in session.execute(statement).all()
    ]


def animals(session: Session) -> list[Animal]:
    """Return the animals a paper can belong to: every one not removed, by code."""
    return list(
        session.scalars(select(Animal).where(Animal.deleted_at.is_(None)).order_by(Animal.uid))
    )


def living_first(found: list[Animal]) -> list[Animal]:
    """Put the animals still kept before the sold and the dead."""
    gone = {AnimalStatus.SOLD, AnimalStatus.DECEASED}
    return sorted(found, key=lambda animal: (animal.status in gone, animal.uid))


def issue(session: Session, animal: Animal, what: Issued, today: date) -> tuple[bytes, str]:
    """Make a document for an animal from its records: the PDF and its file name.

    Raises certificate.CertificateError when the typeface is missing.
    """
    species = session.get(Species, animal.species_id)
    if species is None:
        message = "the animal's species is not in the catalogue"
        raise certificate.CertificateError(message)
    carried = animal_service.carried_genes(session, [animal.id])[animal.id]
    morph = compose_morph_name(carried, load_naming(session))
    if what is Issued.CERTIFICATE:
        brand = branding.brand_of(session)
        data = certificate.CertificateData(
            animal=animal,
            species=species,
            morph=morph,
            carried=carried,
            lineage=pedigree.of(session, animal),
            breeder=brand.name.strip() or get_settings().breeder_name.strip(),
            issued=today,
            brand=brand,
        )
        return certificate.render(data), f"{animal.uid}-certificate-{today.isoformat()}.pdf"
    document = record_sheet.render(
        session, record_sheet.data_for(session, animal, species, morph, today)
    )
    return document, f"{animal.uid}-record-{today.isoformat()}.pdf"


def keep(session: Session, animal: Animal, what: Issued, raw: bytes, name: str) -> Document:
    """Store an issued document among the animal's papers. Raises media.MediaError."""
    return media.store(session, animal, raw, name, KEPT_AS[what])


__all__ = [
    "KEPT_AS",
    "Issued",
    "Paper",
    "animals",
    "issue",
    "keep",
    "listed",
    "living_first",
]
