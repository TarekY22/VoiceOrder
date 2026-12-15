from sqlalchemy import select

from app.db.models import Base, MenuItem
from app.db.session import SessionLocal, engine

MENU_ITEMS = [
    # Wraps
    {
        "name": "Chicken Wrap",
        "category": "wraps",
        "price_cents": 12500,
        "vegetarian": False,
        "allergens": "gluten,dairy",
        "available": True,
    },
    {
        "name": "Chicken Wrap Combo",
        "category": "wraps",
        "price_cents": 18500,
        "vegetarian": False,
        "allergens": "gluten,dairy",
        "available": True,
    },
    {
        "name": "Beef Wrap",
        "category": "wraps",
        "price_cents": 14500,
        "vegetarian": False,
        "allergens": "gluten",
        "available": True,
    },
    {
        "name": "Falafel Wrap",
        "category": "wraps",
        "price_cents": 9500,
        "vegetarian": True,
        "allergens": "gluten,sesame",
        "available": True,
    },
    {
        "name": "Halloumi Wrap",
        "category": "wraps",
        "price_cents": 11500,
        "vegetarian": True,
        "allergens": "gluten,dairy",
        "available": True,
    },
    {
        "name": "Spicy Chicken Wrap",
        "category": "wraps",
        "price_cents": 13500,
        "vegetarian": False,
        "allergens": "gluten,dairy",
        "available": True,
    },
    # Burgers
    {
        "name": "Classic Burger",
        "category": "burgers",
        "price_cents": 16000,
        "vegetarian": False,
        "allergens": "gluten,eggs",
        "available": True,
    },
    {
        "name": "Cheeseburger",
        "category": "burgers",
        "price_cents": 17500,
        "vegetarian": False,
        "allergens": "gluten,dairy,eggs",
        "available": True,
    },
    {
        "name": "Chicken Burger",
        "category": "burgers",
        "price_cents": 15000,
        "vegetarian": False,
        "allergens": "gluten,eggs",
        "available": True,
    },
    {
        "name": "Veggie Burger",
        "category": "burgers",
        "price_cents": 14000,
        "vegetarian": True,
        "allergens": "gluten,soy",
        "available": True,
    },
    {
        "name": "Double Beef Burger",
        "category": "burgers",
        "price_cents": 22000,
        "vegetarian": False,
        "allergens": "gluten,eggs",
        "available": True,
    },
    # Sides
    {
        "name": "French Fries",
        "category": "sides",
        "price_cents": 5500,
        "vegetarian": True,
        "allergens": "",
        "available": True,
    },
    {
        "name": "Onion Rings",
        "category": "sides",
        "price_cents": 6500,
        "vegetarian": True,
        "allergens": "gluten",
        "available": True,
    },
    {
        "name": "Mozzarella Sticks",
        "category": "sides",
        "price_cents": 8500,
        "vegetarian": True,
        "allergens": "gluten,dairy",
        "available": True,
    },
    {
        "name": "Coleslaw",
        "category": "sides",
        "price_cents": 4500,
        "vegetarian": True,
        "allergens": "eggs",
        "available": True,
    },
    {
        "name": "Garlic Bread",
        "category": "sides",
        "price_cents": 5000,
        "vegetarian": True,
        "allergens": "gluten,dairy",
        "available": False,
    },
    # Drinks
    {
        "name": "Lemonade",
        "category": "drinks",
        "price_cents": 4000,
        "vegetarian": True,
        "allergens": "",
        "available": True,
    },
    {
        "name": "Orange Juice",
        "category": "drinks",
        "price_cents": 4500,
        "vegetarian": True,
        "allergens": "",
        "available": True,
    },
    {
        "name": "Cola",
        "category": "drinks",
        "price_cents": 3500,
        "vegetarian": True,
        "allergens": "",
        "available": True,
    },
    {
        "name": "Water",
        "category": "drinks",
        "price_cents": 2000,
        "vegetarian": True,
        "allergens": "",
        "available": True,
    },
    {
        "name": "Iced Tea",
        "category": "drinks",
        "price_cents": 4000,
        "vegetarian": True,
        "allergens": "",
        "available": False,
    },
    # Desserts
    {
        "name": "Chocolate Brownie",
        "category": "desserts",
        "price_cents": 7000,
        "vegetarian": True,
        "allergens": "gluten,dairy,eggs",
        "available": True,
    },
    {
        "name": "Cheesecake",
        "category": "desserts",
        "price_cents": 8500,
        "vegetarian": True,
        "allergens": "gluten,dairy,eggs",
        "available": True,
    },
    {
        "name": "Ice Cream",
        "category": "desserts",
        "price_cents": 6000,
        "vegetarian": True,
        "allergens": "dairy",
        "available": False,
    },
]


def seed_database() -> None:
    Base.metadata.create_all(bind=engine)

    with SessionLocal.begin() as session:
        existing_names = set(session.scalars(select(MenuItem.name)).all())

        new_items = [
            MenuItem(**item)
            for item in MENU_ITEMS
            if item["name"] not in existing_names
        ]

        session.add_all(new_items)

    print(
        f"Seed complete: {len(new_items)} new items inserted, "
        f"{len(existing_names)} existing items found."
    )


if __name__ == "__main__":
    seed_database()
