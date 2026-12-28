"""Тесты отдельных узлов LangGraph и их обработчиков ошибок.

Внешние вызовы LLM и базы данных подменяются моками, а время фиксируется
через FrozenDatetime. Это позволяет проверять ветки узлов без сетевых запросов.
"""

import json
from datetime import datetime, timedelta
from unittest.mock import Mock

import pytest

from src.agent import nodes


class FrozenDatetime(datetime):
    """Фиксированное время для детерминированной проверки таймеров."""

    current = datetime(2026, 1, 2, 12, 0, 0)

    @classmethod
    def now(cls, tz=None):
        return cls.current


@pytest.mark.parametrize(
    ("intent", "expected"),
    [
        ("find_recipe", "recipe_node"),
        ("select_recipe", "select_node"),
        ("previous_step", "step_node"),
        ("next_step", "step_node"),
        ("set_timer", "timer_node"),
        ("ask_question", "question_node"),
        ("unknown", "end_node"),
    ],
)
def test_route_decision_maps_intents(intent, expected):
    """Маршрутизатор должен переводить каждое намерение в свой узел."""
    assert nodes.route_decision({"intent": intent}) == expected


@pytest.mark.parametrize("query", ["назад", "дальше"])
def test_router_handles_step_keywords_without_llm(monkeypatch, query):
    """Команды перехода между шагами должны обрабатываться до обращения к LLM."""
    chat = Mock()
    monkeypatch.setattr(nodes, "chat", chat)

    result = nodes.router_node(
        {"messages": [{"role": "user", "content": query}]}
    )

    assert result["intent"] == (
        "previous_step" if query == "назад" else "next_step"
    )
    chat.assert_not_called()


def test_router_maps_empty_llm_response_to_unknown(monkeypatch):
    """Пустой ответ роутера должен преобразовываться в неизвестное намерение."""
    monkeypatch.setattr(
        nodes,
        "chat",
        Mock(return_value=Mock(message=Mock(content=""))),
    )

    result = nodes.router_node(
        {"messages": [{"role": "user", "content": "Сделай что-нибудь"}]}
    )

    assert result == {"intent": "unknown"}


def test_select_node_rejects_index_outside_recipe_list(monkeypatch):
    """Выбор номера за пределами списка рецептов должен завершаться ошибкой."""
    monkeypatch.setattr(
        nodes,
        "chat",
        Mock(return_value=Mock(message=Mock(content="99"))),
    )

    result = nodes.select_node(
        {
            "messages": [
                {"role": "assistant", "content": "Вот рецепты."},
                {"role": "user", "content": "Выбери первый."},
            ],
            "recipes": [{"id": 1, "name": "Суп"}],
        }
    )

    assert "не понял" in result["messages"][0]["content"]
    assert "current_recipe_id" not in result


def test_recipe_node_requires_initialized_agent(monkeypatch):
    """Поиск рецепта без инициализации агента должен явно завершаться ошибкой."""
    monkeypatch.setattr(nodes, "recipe_agent", None)

    with pytest.raises(RuntimeError, match="RecipeAgent is not initialized"):
        nodes.recipe_node(
            {"messages": [{"role": "user", "content": "Найди рецепт"}]}
        )


def test_step_node_requires_selected_recipe():
    """Переход шагов без выбранного рецепта должен запрашивать выбор."""
    result = nodes.step_node(
        {
            "messages": [{"role": "user", "content": "Дальше"}],
            "intent": "next_step",
        }
    )

    assert "выберите рецепт" in result["messages"][0]["content"].lower()


def test_step_node_handles_missing_steps(monkeypatch):
    """Отсутствие шагов рецепта должно давать понятное сообщение."""
    monkeypatch.setattr(nodes, "get_recipe_steps", Mock(return_value=[]))

    result = nodes.step_node(
        {
            "messages": [{"role": "user", "content": "Дальше"}],
            "intent": "next_step",
            "current_recipe_id": 42,
        }
    )

    assert "не смог найти шаги" in result["messages"][0]["content"].lower()


def test_step_node_handles_completed_recipe(monkeypatch):
    """Попытка перейти за последний шаг должна сообщать о завершении."""
    monkeypatch.setattr(
        nodes,
        "get_recipe_steps",
        Mock(return_value=[{"instruction": "Шаг 1"}]),
    )

    result = nodes.step_node(
        {
            "messages": [{"role": "user", "content": "Дальше"}],
            "intent": "next_step",
            "current_recipe_id": 42,
            "current_step": 2,
        }
    )

    assert "завершили" in result["messages"][0]["content"]


@pytest.mark.parametrize(
    ("llm_answer", "expected"),
    [
        ("не JSON", "надёжно обработать ответ"),
        (
            json.dumps({"answer": 42, "ingredient_changes": []}),
            "надёжно обработать ответ",
        ),
    ],
)
def test_question_node_rejects_malformed_llm_payloads(
    monkeypatch, llm_answer, expected
):
    """Не JSON или JSON с неверным типом answer должен обрабатываться безопасно."""
    monkeypatch.setattr(
        nodes,
        "chat",
        Mock(return_value=Mock(message=Mock(content=llm_answer))),
    )

    result = nodes.question_node(
        {
            "messages": [{"role": "user", "content": "Как искать рецепты?"}],
            "recipes": [],
        }
    )

    assert expected in result["messages"][0]["content"]


def test_question_node_rejects_changes_without_selected_recipe(monkeypatch):
    """Изменение ингредиентов до выбора рецепта не должно применяться."""
    monkeypatch.setattr(
        nodes,
        "chat",
        Mock(
            return_value=Mock(
                message=Mock(
                    content=json.dumps(
                        {
                            "answer": "Заменил ингредиент.",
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
            )
        ),
    )

    result = nodes.question_node(
        {
            "messages": [{"role": "user", "content": "Замени молоко"}],
            "recipes": [],
        }
    )

    assert "Сначала выберите рецепт" in result["messages"][0]["content"]
    assert "recipe_modifications" not in result


@pytest.mark.parametrize(
    ("llm_answer", "expected"),
    [
        ("", "не смог понять"),
        ("-1", "положительное"),
        ("0", "положительное"),
    ],
)
def test_timer_node_rejects_empty_or_nonpositive_answers(
    monkeypatch, llm_answer, expected
):
    """Пустой, нулевой или отрицательный ответ таймера должен отклоняться."""
    monkeypatch.setattr(
        nodes,
        "chat",
        Mock(return_value=Mock(message=Mock(content=llm_answer))),
    )

    result = nodes.timer_node(
        {"messages": [{"role": "user", "content": "Поставь таймер"}]}
    )

    assert expected in result["messages"][0]["content"].lower()


def test_timer_node_sets_seconds_for_fractional_minutes(monkeypatch):
    """Дробное число минут должно переводиться в секунды."""
    monkeypatch.setattr(nodes, "datetime", FrozenDatetime)
    monkeypatch.setattr(
        nodes,
        "chat",
        Mock(return_value=Mock(message=Mock(content="0.5"))),
    )

    result = nodes.timer_node(
        {"messages": [{"role": "user", "content": "Поставь таймер"}]}
    )

    assert result["timer_end"] == FrozenDatetime.current + timedelta(seconds=30)
    assert result["messages"][0]["content"] == "Таймер установлен на 30 секунд."


def test_timer_node_sets_whole_minutes(monkeypatch):
    """Целое число минут должно добавляться к фиксированному времени."""
    monkeypatch.setattr(nodes, "datetime", FrozenDatetime)
    monkeypatch.setattr(
        nodes,
        "chat",
        Mock(return_value=Mock(message=Mock(content="2"))),
    )

    result = nodes.timer_node(
        {"messages": [{"role": "user", "content": "Поставь таймер"}]}
    )

    assert result["timer_end"] == FrozenDatetime.current + timedelta(minutes=2)
    assert result["messages"][0]["content"] == "Таймер установлен на 2 минут."


def test_check_timer_node_resets_expired_timer(monkeypatch):
    """Истёкший таймер должен сбрасываться и уведомлять пользователя."""
    monkeypatch.setattr(nodes, "datetime", FrozenDatetime)

    result = nodes.check_timer_node(
        {"timer_end": FrozenDatetime.current - timedelta(seconds=1)}
    )

    assert result["timer_end"] == datetime(1970, 1, 1)
    assert result["messages"][0]["content"] == "Таймер истек!"


def test_check_timer_node_keeps_active_timer(monkeypatch):
    """Активный таймер не должен изменять состояние графа."""
    monkeypatch.setattr(nodes, "datetime", FrozenDatetime)

    result = nodes.check_timer_node(
        {"timer_end": FrozenDatetime.current + timedelta(seconds=1)}
    )

    assert result == {}
