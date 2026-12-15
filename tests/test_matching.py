from app.tools.matching import match_menu_item


def test_exact_match():
    result = match_menu_item(
        "Chicken Wrap",
        ["Chicken Wrap", "Beef Wrap"],
    )

    assert result.status == "matched"
    assert result.matches[0].name == "Chicken Wrap"


def test_match_with_typo():
    result = match_menu_item(
        "chiken wrap",
        ["Chicken Wrap", "Beef Wrap"],
    )

    assert result.status == "matched"
    assert result.matches[0].name == "Chicken Wrap"


def test_ambiguous_match():
    result = match_menu_item(
        "Chicken Wra",
        ["Chicken Wrap", "Chicken Wrap Combo"],
    )

    assert result.status == "ambiguous"


def test_no_match():
    result = match_menu_item(
        "Sushi",
        ["Chicken Wrap", "Beef Wrap"],
    )

    assert result.status == "not_found"
    assert result.matches == []


def test_empty_query():
    result = match_menu_item(
        "",
        ["Chicken Wrap", "Beef Wrap"],
    )

    assert result.status == "not_found"
    assert result.matches == []


def test_empty_menu():
    result = match_menu_item(
        "Chicken Wrap",
        [],
    )

    assert result.status == "not_found"
    assert result.matches == []
