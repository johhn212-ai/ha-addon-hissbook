"""The breeder's name, contacts and logo: stored once, shown and printed everywhere."""

from __future__ import annotations

import io
from datetime import date

import pytest
from PIL import Image, ImageDraw
from sqlalchemy.orm import Session

from app import branding
from app.ingress import CSRF_COOKIE
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}


def _badge() -> bytes:
    """A green badge with a white spot inside, on plain white."""
    image = Image.new("RGB", (400, 300), "white")
    draw = ImageDraw.Draw(image)
    draw.ellipse((50, 40, 350, 260), fill=(20, 90, 40), outline=(0, 0, 0), width=6)
    draw.ellipse((180, 130, 220, 170), fill="white")
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG")
    return buffer.getvalue()


def test_the_white_round_a_logo_is_cleared_and_the_white_inside_stays() -> None:
    prepared = Image.open(io.BytesIO(branding.prepare_logo(_badge(), clear_white=True)))

    assert prepared.mode == "RGBA"
    width, height = prepared.size
    assert 290 <= width <= 310 and 210 <= height <= 230
    assert prepared.getpixel((0, 0))[3] == 0
    assert prepared.getpixel((width // 2, height // 2))[3] == 255
    kept = Image.open(io.BytesIO(branding.prepare_logo(_badge(), clear_white=False)))
    assert kept.size == (400, 300) and kept.getpixel((0, 0))[3] == 255
    with pytest.raises(branding.BrandingError):
        branding.prepare_logo(b"not a picture", clear_white=True)


def test_the_brand_signs_the_documents(seeded_session: Session) -> None:
    from app import certificate

    branding.save_fields(
        seeded_session,
        {"name": "  Sun & Scale   Pythons ", "phone": "+420 1", "web": "example.org", "email": ""},
    )
    branding.save_logo(seeded_session, _badge(), clear_white=True)
    brand = branding.brand_of(seeded_session)

    assert brand.name == "Sun & Scale Pythons"
    assert brand.signature == "Sun & Scale Pythons · +420 1 · example.org"
    assert brand.has_logo and branding.sized(brand, 160) is not None
    if certificate.fonts_available():
        from sqlalchemy import select

        from app import pedigree
        from app.models import Animal, Species

        species = seeded_session.scalar(select(Species).where(Species.code == "python_regius"))
        assert species is not None
        animal = Animal(uid="PR-0777", species_id=species.id)
        seeded_session.add(animal)
        seeded_session.flush()
        document = certificate.render(
            certificate.CertificateData(
                animal=animal,
                species=species,
                morph="Normal",
                carried=[],
                lineage=pedigree.of(seeded_session, animal),
                breeder=brand.name,
                issued=date(2026, 11, 30),
                brand=brand,
            )
        )
        assert document.startswith(b"%PDF") and b"/Image" in document


def test_my_breeding_on_screen(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        page = client.get("/breeder").text
        token = client.cookies[CSRF_COOKIE]
        saved = client.post(
            "/breeder", data={"csrf_token": token, "name": "Sun & Scale Pythons", "tagline": "x"}
        )
        uploaded = client.post(
            "/breeder/logo",
            data={"csrf_token": token, "clear_white": "1"},
            files={"file": ("logo.jpg", _badge(), "image/jpeg")},
        )
        bad = client.post(
            "/breeder/logo",
            data={"csrf_token": token},
            files={"file": ("logo.png", b"nope", "image/png")},
        )
        logo = client.get("/breeder/logo.png?size=160")
        overview = client.get("/").text
        prices = client.get("/shop/pricelist").text

    assert "Name of the breeding" in page
    assert "Sun &amp; Scale Pythons" in saved.text
    assert "The logo is saved." in uploaded.text
    assert "not a picture this can read" in bad.text
    assert logo.status_code == 200 and logo.headers["content-type"] == "image/png"
    assert 'class="brand-logo"' in overview
    assert "Price list to print" in prices
