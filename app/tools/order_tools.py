from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import MenuItem
from app.tools.matching import MatchResult, match_menu_item


class AddItemInput(BaseModel):
    name: str = Field(min_length=1)
    quantity: int = Field(default=1, ge=1, le=20)
    notes: str = Field(default="", max_length=200)


def resolve_menu_item(
    db: Session,
    name: str,
) -> MenuItem | MatchResult | dict[str, str]:
    menu_items = db.scalars(select(MenuItem)).all()

    item_names = [item.name for item in menu_items]

    result = match_menu_item(name, item_names)

    if result.status != "matched":
        return result

    matched_name = result.matches[0].name

    matched_item = next(item for item in menu_items if item.name == matched_name)

    if not matched_item.available:
        return {"error": "unavailable", "name": matched_item.name}

    return matched_item
