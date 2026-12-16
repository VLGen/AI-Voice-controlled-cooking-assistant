from typing import Annotated, TypedDict
from typing_extensions import NotRequired
from datetime import datetime
import operator

class AgentState(TypedDict):
    messages: Annotated[list[dict], operator.add]               # история сообщений
    # Эти поля заменяются целиком, поэтому None и [] могут сбрасывать состояние.
    current_recipe_id: NotRequired[int | None]                   # id текущего рецепта
    current_step: NotRequired[int | None]                        # следующий номер шага
    timer_end: NotRequired[datetime | None]                      # время окончания таймера
    intent: NotRequired[str]                                     # намерение пользователя
    recipes: NotRequired[list[dict]]                             # результаты поиска
    recipe_modifications: NotRequired[list[dict]]                # изменения рецепта в сессии