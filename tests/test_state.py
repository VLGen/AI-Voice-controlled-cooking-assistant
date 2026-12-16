from unittest.mock import Mock

from src.agent import nodes


def test_new_recipe_search_clears_previous_recipe_state(monkeypatch):
    agent = Mock()
    agent.get_answer.return_value = ("Ничего не найдено", [])
    monkeypatch.setattr(nodes, "recipe_agent", agent)

    result = nodes.recipe_node(
        {
            "messages": [{"role": "user", "content": "Найди новый рецепт"}],
            "current_recipe_id": 25,
            "current_step": 4,
            "recipes": [{"id": 25, "name": "Старый рецепт"}],
            "recipe_modifications": [
                {"ingredient": "Мука", "replacement": "Рисовая мука"}
            ],
        }
    )

    assert result["recipes"] == []
    assert result["current_recipe_id"] is None
    assert result["current_step"] == 1
    assert result["recipe_modifications"] == []


def test_selecting_recipe_resets_step_and_modifications(monkeypatch):
    monkeypatch.setattr(
        nodes,
        "chat",
        Mock(return_value=Mock(message=Mock(content="0"))),
    )
    state = {
        "messages": [
            {"role": "assistant", "content": "Предлагаю рецепт."},
            {"role": "user", "content": "Выбираю первый."},
        ],
        "recipes": [{"id": 42, "name": "Суп"}],
        "current_step": 5,
        "recipe_modifications": [
            {"ingredient": "Мука", "replacement": "Рисовая мука"}
        ],
    }

    result = nodes.select_node(state)

    assert result["current_recipe_id"] == 42
    assert result["current_step"] == 1
    assert result["recipe_modifications"] == []


def test_previous_step_after_completion_returns_last_step(monkeypatch):
    monkeypatch.setattr(
        nodes,
        "get_recipe_steps",
        Mock(return_value=[
            {"instruction": "Шаг 1"},
            {"instruction": "Шаг 2"},
        ]),
    )
    result = nodes.step_node(
        {
            "messages": [{"role": "user", "content": "Назад"}],
            "intent": "previous_step",
            "current_recipe_id": 42,
            "current_step": 3,
        }
    )

    assert result["messages"][0]["content"] == "Шаг 2 из 2: Шаг 2"


def test_step_includes_active_ingredient_modifications(monkeypatch):
    monkeypatch.setattr(
        nodes,
        "get_recipe_steps",
        Mock(return_value=[{"instruction": "Добавьте молоко."}]),
    )
    result = nodes.step_node(
        {
            "messages": [{"role": "user", "content": "Дальше"}],
            "intent": "next_step",
            "current_recipe_id": 42,
            "current_step": 1,
            "recipe_modifications": [{
                "ingredient": "Молоко",
                "replacement": "Сливки",
                "amount": "200",
                "unit": "мл",
            }],
        }
    )

    assert "Добавьте Сливки." in result["messages"][0]["content"]
    assert "Молоко заменён на Сливки: 200 мл" in result["messages"][0]["content"]
