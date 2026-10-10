"""Decide which of the ranked results are actually good matches.

A fixed top-N always shows something, even when nothing fits. Instead a photo
counts as a "best" match only if it clears an absolute floor and is not far
behind the top result, measured against how the query scores on the library
as a whole (its median score).
"""

from __future__ import annotations

import numpy as np

DUPLICATE = 0.985  # an uploaded photo that is already in the library


def threshold(background: np.ndarray, top: float, floor: float, near_top: float) -> float:
    """Score a hit must reach.

    ``near_top`` is the share of the top result's lift over the library median
    that a hit may fall short by: 0 keeps only ties with the top, 1 keeps
    everything above the median.
    """
    median = float(np.median(background)) if background.size else 0.0
    return max(floor, top - near_top * max(top - median, 0.0))


def count_best(scores: list[float], background: np.ndarray, floor: float, near_top: float) -> int:
    """How many of the descending ``scores`` are confident matches."""
    reference = next((s for s in scores if s < DUPLICATE), None)
    duplicates = sum(1 for s in scores if s >= DUPLICATE)
    if reference is None:
        return duplicates
    cut = threshold(background, reference, floor, near_top)
    return sum(1 for score in scores if score >= cut)
