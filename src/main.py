import logging

from src.agent.graph import app
from src.agent.nodes import initialize_recipe_agent
from src.speech_recognition import initialize_speech_recognition

# Конфигурация для работы с потоками
THREAD_CONFIG = {"configurable": {"thread_id": "cli"}}


def main():
    logging.basicConfig(level=logging.INFO)
    print("Инициализация агента...")
    initialize_speech_recognition()
    initialize_recipe_agent()
    first_query = True
    # Бесконечный цикл для продолжения общения с агентом
    while True:

        if first_query:
            query = input("\nЧто вы желаете приготовить? (или 'выход' для завершения):\n")
            first_query = False
        else:
            query = input("\nЧто делаем дальше?\n")

        if query.lower() in ["выход", "exit", "quit"]:
            print("\nЗавершение работы агента.\n")
            break

        if not query.strip():
            print("Кажется, вы ничего не написали. Пожалуйста, введите запрос.")
            continue

        result = app.invoke(
            {
                "messages": [{"role": "user", "content": query}],
            },
            config=THREAD_CONFIG,
        )

        # Сохраняем последнее сообщение пользователя
        messages = result["messages"]
        last_user_idx = max(i for i, m in enumerate(messages) if m["role"] == "user")

        # Выводим всё, что было сгенерировано после него
        for msg in messages[last_user_idx + 1:]:
            if msg["role"] == "assistant":
                print(f"\nОтвет: {msg['content']}")
            else:
                print("\nПока умею искать рецепты. Переформулируйте запрос, например: хочу приготовить борщ.")



if __name__ == "__main__":
    main()
