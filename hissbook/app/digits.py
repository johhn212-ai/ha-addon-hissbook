"""Reading whole numbers out of what a browser sent.

``str.isdigit`` says yes to far more than 0 to 9: superscripts, circled
digits and the digits of other scripts all pass it, and ``int`` then refuses
most of them. A check that lets "²" through and a conversion that raises on
it is a 500 page for anyone who edits a query string. Everything that turns a
form field or a query parameter into an identifier asks here instead.
"""

from __future__ import annotations


def is_whole(text: object) -> bool:
    """Whether text is a non-negative whole number written in the digits 0 to 9."""
    return isinstance(text, str) and text.isascii() and text.isdigit()


__all__ = ["is_whole"]
