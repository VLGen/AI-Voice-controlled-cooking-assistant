from unittest.mock import Mock

from src.agent.recipe_agent import RecipeAgent


def test_get_answer_returns_recipes_for_this_call(monkeypatch):
    agent = RecipeAgent.__new__(RecipeAgent)
    agent.model = "test-llm"
    agent.system_prompt_text = "test prompt"
    recipes = [{"id": 1, "name": "Borscht"}]
    captured = {}

    monkeypatch.setattr(agent, "get_recipes", lambda query: recipes)

    def generate_answer(query, **kwargs):
        captured.update(kwargs)
        return "Found recipes"

    monkeypatch.setattr("src.agent.recipe_agent.generate_answer", generate_answer)

    result = agent.get_answer("borscht")

    assert result == ("Found recipes", recipes)
    assert captured["recipes"] is recipes
    assert not hasattr(agent, "recipes")


def test_router_passes_history_to_llm(monkeypatch):
    monkeypatch.setenv("LLM", "test-llm")

    from src.agent import nodes

    history = [
        {"role": "user", "content": "Найди суп с грибами"},
        {"role": "assistant", "content": "Нашёл два рецепта"},
    ]
    messages = [*history, {"role": "user", "content": "Давай второй"}]
    captured = {}

    def fake_chat(**kwargs):
        captured.update(kwargs)
        return Mock(message=Mock(content="select_recipe"))

    monkeypatch.setattr(nodes, "chat", fake_chat)

    result = nodes.router_node({"messages": messages})

    assert result == {"intent": "select_recipe"}
    assert captured["messages"] == [
        {"role": "system", "content": nodes.ROUTER_PROMPT_TEXT},
        *history,
        {"role": "user", "content": "Давай второй"},
    ]


def test_initialize_recipe_agent_loads_only_once(monkeypatch):
    from src.agent import nodes

    agent = object()
    recipe_agent_factory = Mock(return_value=agent)
    monkeypatch.setattr(nodes, "recipe_agent", None)
    monkeypatch.setattr(nodes, "RecipeAgent", recipe_agent_factory)
    monkeypatch.setattr(nodes, "MODEL", "test-llm")

    assert nodes.initialize_recipe_agent() is agent
    assert nodes.initialize_recipe_agent() is agent
    recipe_agent_factory.assert_called_once_with(llm="test-llm")
