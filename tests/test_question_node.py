import json
from unittest.mock import Mock

from src.agent import nodes


def test_question_node_applies_valid_explicit_ingredient_change(monkeypatch):
    recipe = {
        "name": "Суп",
        "description": None,
        "cooking_time_minutes": None,
        "servings": None,
        "ingredients": [{"name": "Молоко", "amount": "200", "unit": "мл"}],
        "steps": [],
    }
    monkeypatch.setattr(
        nodes, "get_recipe_context", Mock(return_value=recipe)
    )
    monkeypatch.setattr(
        nodes,
        "chat",
        Mock(return_value=Mock(
            message=Mock(
                content=json.dumps(
                    {
                        "answer": "Заменил молоко на сливки.",
                        "ingredient_changes": [{
                            "ingredient": "Молоко",
                            "replacement": "Сливки",
                            "amount": "200",
                            "unit": "мл",
                        }],
                    },
                    ensure_ascii=False,
                )
            )
        )),
    )

    result = nodes.question_node(
        {
            "messages": [{
                "role": "user",
                "content": "Замени молоко на сливки.",
            }],
            "current_recipe_id": 42,
            "recipes": [],
        }
    )

    assert result["recipe_modifications"] == [{
        "ingredient": "Молоко",
        "replacement": "Сливки",
        "amount": "200",
        "unit": "мл",
    }]
    assert result["messages"][0]["content"] == "Заменил молоко на сливки."


def test_question_node_does_not_apply_unknown_ingredient(monkeypatch):
    recipe = {
        "name": "Суп",
        "description": None,
        "cooking_time_minutes": None,
        "servings": None,
        "ingredients": [{"name": "Молоко", "amount": "200", "unit": "мл"}],
        "steps": [],
    }
    monkeypatch.setattr(
        nodes, "get_recipe_context", Mock(return_value=recipe)
    )
    monkeypatch.setattr(
        nodes,
        "chat",
        Mock(return_value=Mock(
            message=Mock(
                content=json.dumps(
                    {
                        "answer": "Готово.",
                        "ingredient_changes": [{
                            "ingredient": "Мука",
                            "replacement": "Крахмал",
                            "amount": "",
                            "unit": "",
                        }],
                    },
                    ensure_ascii=False,
                )
            )
        )),
    )

    result = nodes.question_node(
        {
            "messages": [{
                "role": "user",
                "content": "Замени муку на крахмал.",
            }],
            "current_recipe_id": 42,
            "recipes": [],
        }
    )

    assert "recipe_modifications" not in result
    assert "не смог сопоставить ингредиент" in result["messages"][0]["content"]


def test_question_node_applies_quantity_change_without_replacement(monkeypatch):
    recipe = {
        "name": "Суп",
        "description": None,
        "cooking_time_minutes": None,
        "servings": None,
        "ingredients": [{"name": "Молоко", "amount": "200", "unit": "мл"}],
        "steps": [],
    }
    monkeypatch.setattr(
        nodes, "get_recipe_context", Mock(return_value=recipe)
    )
    monkeypatch.setattr(
        nodes,
        "chat",
        Mock(return_value=Mock(
            message=Mock(
                content=json.dumps({
                    "answer": "Количество молока изменено.",
                    "ingredient_changes": [{
                        "ingredient": "Молоко",
                        "replacement": "",
                        "amount": "300",
                        "unit": "мл",
                    }],
                })
            )
        )),
    )

    result = nodes.question_node(
        {
            "messages": [{
                "role": "user",
                "content": "Увеличь молоко до 300 мл.",
            }],
            "current_recipe_id": 42,
        }
    )

    assert result["recipe_modifications"] == [{
        "ingredient": "Молоко",
        "replacement": "",
        "amount": "300",
        "unit": "мл",
    }]


def test_question_about_catalog_searches_and_saves_candidates(monkeypatch):
    recipes = [{"id": 5, "name": "Борщ"}]
    agent = Mock()
    agent.get_recipes.return_value = recipes
    monkeypatch.setattr(nodes, "recipe_agent", agent)
    monkeypatch.setattr(
        nodes,
        "chat",
        Mock(return_value=Mock(
            message=Mock(
                content=json.dumps({
                    "answer": "Вот подходящий пример из каталога.",
                    "ingredient_changes": [],
                })
            )
        )),
    )

    result = nodes.question_node(
        {
            "messages": [{
                "role": "user",
                "content": "Какие рецепты есть?",
            }],
            "recipes": [],
        }
    )

    agent.get_recipes.assert_called_once_with("Какие рецепты есть?")
    assert result["recipes"] == recipes
