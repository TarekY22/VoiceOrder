from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import MenuItem


class MenuItemView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    category: str
    price_cents: int
    vegetarian: bool
    allergens: str
    available: bool


def search_menu(
    db: Session,
    query: str | None = None,
    category: str | None = None,
    vegetarian: bool | None = None,
    exclude_allergen: str | None = None,
) -> list[MenuItemView]:
    statement = select(MenuItem)

    if query:
        statement = statement.where(MenuItem.name.ilike(f"%{query.strip()}%"))

    if category:
        statement = statement.where(MenuItem.category.ilike(category.strip()))

    if vegetarian is not None:
        statement = statement.where(MenuItem.vegetarian.is_(vegetarian))

    if exclude_allergen:
        allergen = exclude_allergen.strip().lower()
        statement = statement.where(~MenuItem.allergens.ilike(f"%{allergen}%"))

    statement = statement.order_by(MenuItem.category, MenuItem.name)

    items = db.scalars(statement).all()

    return [MenuItemView.model_validate(item) for item in items]
