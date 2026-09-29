"""Only the digits 0 to 9 make a number out of a form field or a query string."""

from __future__ import annotations

from http import HTTPStatus

import pytest

from app.digits import is_whole
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}
# A superscript two, a circled one and an Arabic-Indic five: str.isdigit says
# yes to all three and int() refuses the first two.
TRICKY = [chr(0x00B2), chr(0x2460), chr(0x0665)]


@pytest.mark.parametrize(
    ("text", "whole"),
    [("0", True), ("42", True), ("", False), ("-1", False), ("4.2", False), (" 7", False)],
)
def test_plain_digits_are_a_whole_number(text: str, whole: bool) -> None:
    assert is_whole(text) is whole


@pytest.mark.parametrize("text", TRICKY)
def test_digits_of_other_kinds_are_not(text: str) -> None:
    assert text.isdigit()
    assert not is_whole(text)


def test_something_that_is_not_text_is_not_a_number() -> None:
    assert not is_whole(None)
    assert not is_whole(7)


@pytest.mark.parametrize("text", TRICKY)
@pytest.mark.parametrize(
    "path",
    [
        "/genetics?sire_id={text}&dam_id={text}",
        "/labels?species_id={text}",
        "/animals/new?species_id={text}",
        "/animals?species_id={text}",
    ],
)
def test_an_edited_address_is_not_a_server_error(
    build_client: ClientFactory, path: str, text: str
) -> None:
    with build_client(ENGLISH) as client:
        response = client.get(path.format(text=text))

    assert response.status_code < HTTPStatus.INTERNAL_SERVER_ERROR
