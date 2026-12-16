import json
from unittest.mock import Mock
from uuid import uuid4

from src.agent import nodes
from src.agent.graph import app


def test_graph_routes_question_from_minimal_initial_state(monkeypatch):
    responses = iter([
        "ask_question",
        json.dumps({
            "answer": "Можно искать рецепты по названию или ингредиентам.",
            "ingredient_changes": [],
        }),
    ])
    monkeypatch.setattr(
        nodes,
        "chat",
        lambda **_: Mock(message=Mock(content=next(responses))),
    )

    result = app.invoke(
        {"messages": [{"role": "user", "content": "Как искать рецепты?"}]},
        config={"configurable": {"thread_id": str(uuid4())}},
    )

    assert result["messages"][-1] == {
        "role": "assistant",
        "content": "Можно искать рецепты по названию или ингредиентам.",
    }
