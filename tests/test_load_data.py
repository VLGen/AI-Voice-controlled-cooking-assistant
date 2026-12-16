from unittest.mock import Mock

from scripts.load_data import insert_recipe


def test_insert_recipe_skips_existing_recipe():
    cursor = Mock()
    cursor.fetchone.return_value = (17,)

    recipe_id, inserted = insert_recipe(
        cursor,
        {
            "title": "Суп",
            "description": "Описание",
            "link": "https://example.test/recipe",
        },
    )

    assert recipe_id == 17
    assert not inserted
    cursor.execute.assert_called_once()
