import os
import logging
import re
import json
from src.agent.recipe_agent import RecipeAgent
from src.agent.state import AgentState
from src.rag.recipe_context import get_recipe_context
from src.rag.steps import get_recipe_steps
from datetime import datetime, timedelta
from pathlib import Path
from dotenv import load_dotenv
from ollama import chat

logger = logging.getLogger(__name__)                                           # логирование
env_path = Path(__file__).resolve().parents[2] / ".env"
load_dotenv(dotenv_path=env_path)
MODEL = os.getenv("LLM")                                                      # модель LLM
ROUTER_PROMPT = Path(__file__).parents[0] / "prompts" / "router_prompt.md"    # путь к промпту для определения намерения
ROUTER_PROMPT_TEXT = ROUTER_PROMPT.read_text(encoding="utf-8")                # текст промпта для определения намерения
SELECT_PROMPT = Path(__file__).parents[0]/ "prompts" / "select_prompt.md"     # путь к промпту для выбора рецепта
SELECT_PROMPT_TEXT = SELECT_PROMPT.read_text(encoding="utf-8")                # текст промпта для выбора рецепта
TIMER_PROMPT = Path(__file__).parents[0] / "prompts" / "timer_prompt.md"      # путь к промпту для таймера
TIMER_PROMPT_TEXT = TIMER_PROMPT.read_text(encoding="utf-8")                  # текст промпта для таймера
QUESTION_PROMPT = Path(__file__).parents[0] / "prompts" / "question_prompt.md"
QUESTION_PROMPT_TEXT = QUESTION_PROMPT.read_text(encoding="utf-8")
recipe_agent: RecipeAgent | None = None
CATALOG_QUERY_PATTERN = re.compile(
    r"\b(?:каталог|меню|список)\b"
    r"|\b(?:какие|какой|что|покажи|перечисли)\b.{0,50}"
    r"\b(?:рецепт\w*|блюд\w*|приготов\w*)\b"
    r"|\b(?:есть|доступны)\b.{0,50}\b(?:рецепт\w*|блюд\w*)\b",
    re.IGNORECASE,
)


def initialize_recipe_agent() -> RecipeAgent:
    """Загружает ресурсы агента один раз при старте приложения."""
    global recipe_agent
    if recipe_agent is None:
        recipe_agent = RecipeAgent(llm=MODEL)
    return recipe_agent


def router_node(state: AgentState) -> dict:
    """Получение намерения из запроса"""

    last_message, history = _get_last_user_query_and_history(state)

    # Проверка на ключевые слова для перехода к предыдущему или следующему шагу
    if re.search(
        r"\b(?:назад|предыдущ\w*|прошл\w*|вернись|вернуться|верни)\b",
        last_message,
    ):
        logger.info("Намерение пользователя определено: previous_step")
        return {"intent": "previous_step"}
    if re.search(r"\b(?:дальше|следующ\w*)\b", last_message):
        logger.info("Намерение пользователя определено: next_step")
        return {"intent": "next_step"}

    response = chat(
        model=MODEL,
        messages=[
            {"role": "system", "content": ROUTER_PROMPT_TEXT},
            *history,
            {"role": "user", "content": last_message}
        ],
        options={
            "num_ctx": 8192,
        },
    )
    intent = (response.message.content or "").strip().lower()
    if not intent:
        logger.info("Роутер вернул пустую строку.")
        intent = "unknown"
    logger.info("Намерение пользователя определено: %s", intent)
    return {"intent": intent}

def recipe_node(state: AgentState) -> dict:
    """Поиск рецепта"""
    if recipe_agent is None:
        raise RuntimeError(
            "RecipeAgent is not initialized. "
            "Call initialize_recipe_agent() during application startup."
        )
    query, history = _get_last_user_query_and_history(state)
    answer, recipes = recipe_agent.get_answer(query, history=history)
    logger.info(f"Найдено рецептов: {len(recipes)}")
    # Новый поиск завершает прежнее приготовление и очищает его изменения.
    return {
        "messages": [{"role": "assistant", "content": answer}],
        "recipes": recipes,
        "current_recipe_id": None,
        "current_step": 1,
        "recipe_modifications": [],
    }

def route_decision(state: AgentState) -> str:
    """Выбор следующего узла"""
    if "find_recipe" in state["intent"]:
        return "recipe_node"
    elif "select_recipe" in state["intent"]:
        return "select_node"
    elif "previous_step" in state["intent"] or "next_step" in state["intent"]:
        return "step_node"
    elif "set_timer" in state["intent"]:
        return "timer_node"
    elif "ask_question" in state["intent"]:
        return "question_node"
    return "end_node"

def select_node(state: AgentState) -> dict:
    """Выбор рецепта"""
    query, _ = _get_last_user_query_and_history(state)
    recipes = state.get("recipes", [])

    # Достаем предыдущий ответ ассистента
    previous_answer = ""
    if len(state["messages"]) >= 2:
        previous_answer = state["messages"][-2]["content"]

    # Формируем текст с рецептами для LLM
    recipes_text = "\n".join(
        f"[{index}] {recipe['name']}"
        for index, recipe in enumerate(recipes)
    )

    # Собираем запрос для LLM
    user_content = f"""Предыдущий ответ ассистента (для контекста):
    {previous_answer}

    Список рецептов:
    {recipes_text}

    Запрос пользователя: {query}"""

    response = chat(
        model=MODEL,
        messages=[
            {"role": "system", "content": SELECT_PROMPT_TEXT},
            {"role": "user", "content": user_content},
        ],
        options={
            "num_ctx": 8192,
        },
    )
    answer = (response.message.content or "").strip()
    logger.info("\n[DEBUG] Сырой ответ LLM в select_node: '%s'\n", answer)

    match = re.search(r'\d+', answer)
    if match:
        selected_index = int(match.group())
    else:
        selected_index = -1

    print(f"[DEBUG] len(recipes) = {len(recipes)}")
    # Проверяем корректность выбранного индекса
    if selected_index < 0 or selected_index >= len(recipes):
        return {
            "messages": [{
                "role": "assistant",
                "content": "Я не понял, какой рецепт вы выбрали. Пожалуйста, повторите еще раз.",
            }]
        }
    recipe = recipes[selected_index]
    # Шаги и правки ингредиентов относятся только к выбранному рецепту.
    return {
        "current_recipe_id": recipe["id"],
        "current_step": 1,
        "recipe_modifications": [],
        "messages": [{
            "role": "assistant",
            "content": f"Отлично! Вы выбрали {recipe['name']}. Теперь мы можем приступать к приготовлению. Дайте знать, когда будете готовы, и я расскажу вам пошаговый рецепт.",
        }],
    }

def step_node(state: AgentState) -> dict:
    """Обработка шагов рецепта"""

    # Получаем текущий рецепт и шаг
    recipe_id = state.get("current_recipe_id")
    if recipe_id is None:
        return {
            "messages": [{
                "role": "assistant",
                "content": "Пожалуйста, выберите рецепт перед тем, как мы начнем готовить.",
            }]
        }

    # Получаем шаги рецепта из базы данных
    steps = get_recipe_steps(recipe_id)
    if not steps:
        return {
            "messages": [{
                "role": "assistant",
                "content": "Извините, я не смог найти шаги для этого рецепта.",
            }]
        }

    current_step = state.get("current_step") or 1
    if state["intent"] == "previous_step":
        if current_step > len(steps):
            current_step = len(steps)
        else:
            current_step = max(1, current_step - 2)

    if current_step > len(steps):
        return {
            "messages": [{
                "role": "assistant",
                "content": "Вы уже завершили все шаги рецепта. Приятного аппетита!",
            }]
        }

    # Получаем текущий шаг и формируем ответ
    step = steps[current_step - 1]
    modifications = state.get("recipe_modifications", [])
    instruction = step["instruction"]
    modification_note = ""
    if modifications:
        change_descriptions = []
        for item in modifications:
            description = item["ingredient"]
            replacement = item.get("replacement", "")
            if replacement and replacement.casefold() != description.casefold():
                # Подмена в тексте не должна оставлять исходный ингредиент в шаге.
                instruction = re.sub(
                    re.escape(description),
                    replacement,
                    instruction,
                    flags=re.IGNORECASE,
                )
                description += f" заменён на {replacement}"
            amount = item.get("amount", "")
            unit = item.get("unit", "")
            if amount or unit:
                description += f": {amount} {unit}".rstrip()
            change_descriptions.append(description)
        changes = "; ".join(change_descriptions)
        modification_note = f" Учтите изменения рецепта: {changes}."
    return {
        "current_step": current_step + 1,
        "messages": [{
            "role": "assistant",
            "content": (
                f"Шаг {current_step} из {len(steps)}: "
                f"{instruction}{modification_note}"
            ),
        }],
    }

def question_node(state: AgentState) -> dict:
    """Отвечает на вопросы по приложению, каталогу и выбранному рецепту."""
    query, history = _get_last_user_query_and_history(state)
    recipe_id = state.get("current_recipe_id")
    recipe_context = None
    recipes = state.get("recipes", [])

    if recipe_id is not None:
        recipe_context = get_recipe_context(recipe_id)
    elif not recipes and CATALOG_QUERY_PATTERN.search(query):
        # Каталог должен содержать реальные рецепты, а не выдуманные LLM.
        if recipe_agent is None:
            raise RuntimeError(
                "RecipeAgent is not initialized. "
                "Call initialize_recipe_agent() during application startup."
            )
        recipes = recipe_agent.get_recipes(query)

    response = chat(
        model=MODEL,
        messages=[
            {"role": "system", "content": QUESTION_PROMPT_TEXT},
            *history,
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "question": query,
                        "selected_recipe": recipe_context,
                        "available_recipes": recipes,
                        "active_modifications": state.get(
                            "recipe_modifications", []
                        ),
                        "application_capabilities": {
                            "search": "Подбирает до пяти похожих рецептов.",
                            "selection": "Позволяет выбрать рецепт из предложенных.",
                            "steps": "Показывает следующий и предыдущий шаг.",
                            "ingredient_changes": (
                                "Явные изменения можно применить в текущем "
                                "диалоге; они не меняют запись в базе."
                            ),
                            "timer": (
                                "Таймер проверяется при следующем сообщении, "
                                "самостоятельного уведомления по времени нет."
                            ),
                        },
                    },
                    ensure_ascii=False,
                ),
            },
        ],
        options={"num_ctx": 8192},
    )
    raw_answer = (response.message.content or "").strip()
    try:
        payload = json.loads(raw_answer)
    except json.JSONDecodeError:
        logger.exception("Не удалось разобрать JSON-ответ узла вопросов.")
        return {
            "messages": [{
                "role": "assistant",
                "content": (
                    "Не получилось надёжно обработать ответ. "
                    "Пожалуйста, переформулируйте вопрос."
                ),
            }]
        }

    if not isinstance(payload, dict) or not isinstance(payload.get("answer"), str):
        logger.error("Узел вопросов вернул JSON без текстового поля answer.")
        return {
            "messages": [{
                "role": "assistant",
                "content": (
                    "Не получилось надёжно обработать ответ. "
                    "Пожалуйста, переформулируйте вопрос."
                ),
            }]
        }

    answer = payload["answer"].strip()
    proposed_changes = payload.get("ingredient_changes", [])
    if not answer or not isinstance(proposed_changes, list):
        return {
            "messages": [{
                "role": "assistant",
                "content": (
                    "Не получилось надёжно обработать ответ. "
                    "Пожалуйста, переформулируйте вопрос."
                ),
            }]
        }

    if proposed_changes:
        if recipe_id is None or recipe_context is None:
            answer = "Сначала выберите рецепт, и тогда я смогу применить изменения."
            proposed_changes = []
        else:
            # Не применяем изменения, если исходного ингредиента нет в рецепте.
            ingredients = {
                item["name"].strip().casefold()
                for item in recipe_context["ingredients"]
            }
            validated_changes = []
            for change in proposed_changes:
                if not isinstance(change, dict):
                    validated_changes = []
                    break
                ingredient = change.get("ingredient")
                replacement = change.get("replacement")
                amount = change.get("amount") or ""
                unit = change.get("unit") or ""
                if (
                    not isinstance(ingredient, str)
                    or not isinstance(replacement, str)
                    or ingredient.strip().casefold() not in ingredients
                    or not isinstance(amount, (str, int, float))
                    or not isinstance(unit, str)
                    or not replacement.strip() and not (amount or unit)
                ):
                    validated_changes = []
                    break
                validated_changes.append({
                    "ingredient": ingredient.strip(),
                    "replacement": replacement.strip(),
                    "amount": str(amount).strip(),
                    "unit": unit.strip(),
                })

            if not validated_changes:
                answer = (
                    "Не применил изменение: не смог сопоставить ингредиент "
                    "с выбранным рецептом. Уточните его название."
                )
            else:
                current_modifications = list(
                    state.get("recipe_modifications", [])
                )
                for change in validated_changes:
                    current_modifications = [
                        item for item in current_modifications
                        if item["ingredient"].casefold()
                        != change["ingredient"].casefold()
                    ]
                    current_modifications.append(change)
                # Правки живут только в состоянии диалога, оригинал в БД не меняется.
                return {
                    "recipe_modifications": current_modifications,
                    "messages": [{"role": "assistant", "content": answer}],
                }

    result = {"messages": [{"role": "assistant", "content": answer}]}
    if recipes and recipe_id is None:
        result["recipes"] = recipes
    return result

def timer_node(state: AgentState) -> dict:
    """Обработка таймера"""
    query, _ = _get_last_user_query_and_history(state)
    response = chat(
        model=MODEL,
        messages=[
            {"role": "system", "content": TIMER_PROMPT_TEXT},
            {"role": "user", "content": query}
        ],
        options={
            "num_ctx": 8192,
        },
    )
    answer = (response.message.content or "").strip()
    logger.info("\n[DEBUG] Сырой ответ LLM в timer_node: '%s'\n", answer)

    if not answer:
        return {
            "messages": [{
                "role": "assistant",
                "content": "Извините, я не смог понять ваш запрос. Пожалуйста, уточните, сколько времени вы хотите установить для таймера.",
            }]
        }

    if re.search(r"-?\d+(?:[.,]\d+)?", answer):
        # Если в ответе есть число, предполагаем, что это количество минут
        time = float(re.search(r"-?\d+(?:[.,]\d+)?", answer).group().replace(",", "."))
        if time <= 0:
            return {
                "messages": [{
                    "role": "assistant",
                    "content": "Пожалуйста, укажите положительное количество минут для таймера.",
                }]
            }

        # Если время меньше 1 минуты, устанавливаем таймер в секундах
        elif time < 1:
            seconds = int(round(time * 60))
            timer_end = datetime.now() + timedelta(seconds=seconds)
            return {
                "timer_end": timer_end,
                "messages": [{
                    "role": "assistant",
                    "content": f"Таймер установлен на {seconds} секунд.",
                }]
            }

        # Прибавляем к текущему времени количество минут и устанавливаем таймер
        time = int(time)  # Преобразуем в целое число минут
        timer_end = datetime.now() + timedelta(minutes=time)
        return {
            "timer_end": timer_end,
            "messages": [{
                "role": "assistant",
                "content": f"Таймер установлен на {time} минут."
            }]
        }
    else:
        return {
            "messages": [{
                "role": "assistant",
                "content": "Извините, я не смог понять ваш запрос. Пожалуйста, уточните, сколько времени вы хотите установить для таймера.",
            }]
        }

def check_timer_node(state: AgentState) -> dict:
    """Проверка таймера"""
    timer_end = state.get("timer_end")

    # Использую datetime(1970, 1, 1) как зануление таймера для обхода функции-редьюсера
    if timer_end and timer_end > datetime(1970, 1, 1):
        # Проверяем истек ли таймер
        if datetime.now() >= timer_end:
            return {
                "timer_end": datetime(1970, 1, 1),
                "messages": [{
                    "role": "assistant",
                    "content": "Таймер истек!"
                }]
            }
    # Если таймер не истек или его нет - ничего не меняем
    return {}

def _get_last_user_query_and_history(state: AgentState) -> tuple[str, list[dict]]:
    """Возвращает последний запрос пользователя и историю до этого запроса"""
    messages = state["messages"]
    # Ищем с конца индекс последнего сообщения от пользователя
    for i in range(len(messages) - 1, -1, -1):
        if messages[i]["role"] == "user":
            query = messages[i]["content"]
            history = messages[:i][-10:] # Берем историю только ДО текущего запроса
            return query, history
    return "", []