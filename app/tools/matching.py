from typing import Literal

from pydantic import BaseModel
from rapidfuzz import fuzz, process


class MatchCandidate(BaseModel):
    name: str
    score: float


class MatchResult(BaseModel):
    status: Literal["matched", "ambiguous", "not_found"]
    matches: list[MatchCandidate]


def match_menu_item(
    query: str,
    menu_items: list[str],
) -> MatchResult:
    if not query.strip() or not menu_items:
        return MatchResult(status="not_found", matches=[])

    normalized_query = query.strip().casefold()

    exact_match = next(
        (name for name in menu_items if name.casefold() == normalized_query),
        None,
    )

    if exact_match:
        return MatchResult(
            status="matched",
            matches=[MatchCandidate(name=exact_match, score=100.0)],
        )

    results = process.extract(
        normalized_query,
        menu_items,
        scorer=fuzz.WRatio,
        limit=5,
    )

    if not results or results[0][1] < 70:
        return MatchResult(status="not_found", matches=[])

    matches = [
        MatchCandidate(name=name, score=score)
        for name, score, _ in results
        if score >= 70
    ]

    best_score = results[0][1]
    second_score = results[1][1] if len(results) > 1 else 0

    if best_score >= 75 and best_score - second_score > 15:
        return MatchResult(
            status="matched",
            matches=[matches[0]],
        )

    return MatchResult(status="ambiguous", matches=matches)
