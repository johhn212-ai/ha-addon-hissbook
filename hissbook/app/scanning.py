"""Reading the code on a label out of a photograph.

The Home Assistant app scans a label itself and hands the panel the text
(``static/scan.js``). A phone's browser cannot: a page may use the live camera
only over https, and most homes reach Home Assistant over plain http. What a
browser may always do is take one photograph and send it, so that is the other
way in, and this is where the photograph is read. It is never kept.
"""

from __future__ import annotations

from typing import Final

import zxingcpp
from PIL import Image

from app import codes, media, tags

# A label photographed from arm's length is a small part of a large picture, so
# the picture is read whole first. A code that fills a blurred or noisy one is
# read more easily once it has been shrunk.
EDGES_PX: Final[tuple[int, ...]] = (4096, 1600, 800)


def _ours(text: str) -> bool:
    """Whether this is a code the add-on prints: its own, or a Home Assistant tag."""
    return tags.parse(text) is not None or text.strip().upper().startswith(codes.PREFIX)


def _area(found: zxingcpp.Barcode) -> int:
    corners = found.position
    points = (corners.top_left, corners.top_right, corners.bottom_right, corners.bottom_left)
    xs = [point.x for point in points]
    ys = [point.y for point in points]
    return (max(xs) - min(xs)) * (max(ys) - min(ys))


def read_code(raw: bytes) -> str | None:
    """Return the text of the code in a photograph, or None when there is none.

    With several labels in the picture the largest one wins, which is the one
    the camera was held up to; a code from this collection goes before a
    barcode on whatever else was in view.

    Raises :class:`media.MediaError` for something that is not a picture.
    """
    picture = media.decode_picture(raw).convert("L")
    for edge in EDGES_PX:
        attempt = picture
        if max(picture.size) > edge:
            attempt = picture.copy()
            attempt.thumbnail((edge, edge), Image.Resampling.BILINEAR)
        elif edge != EDGES_PX[0]:
            # Already read at this size.
            continue
        found = [item for item in zxingcpp.read_barcodes(attempt) if item.text]
        if found:
            return max(found, key=lambda item: (_ours(item.text), _area(item))).text
    return None


__all__ = ["read_code"]
