import logging
from uuid import uuid4

import gradio as gr

from src.speech_recognition import process_voice_command

logger = logging.getLogger(__name__)


def new_thread_id() -> str:
    return str(uuid4())


def respond(
    message: str,
    history: list[dict[str, str]] | None,
    thread_id: str,
) -> tuple[str, list[dict[str, str]]]:
    message = message.strip()
    if not message:
        return "", history or []

    from src.agent.graph import app as agent

    result = agent.invoke(
        {
            "messages": [{"role": "user", "content": message}],
        },
        config={"configurable": {"thread_id": thread_id}},
    )
    last_message = result["messages"][-1]
    if last_message.get("role") == "assistant":
        answer = last_message["content"]
    else:
        answer = (
            "Пока умею искать рецепты. Переформулируйте запрос, "
            "например: хочу приготовить борщ."
        )

    updated_history = list(history or [])
    updated_history.extend(
        [
            {"role": "user", "content": message},
            {"role": "assistant", "content": answer},
        ]
    )
    return "", updated_history


def clear_chat() -> tuple[str, list[dict[str, str]], str]:
    return "", [], new_thread_id()


def respond_from_audio(
    audio_path: str | None,
    history: list[dict[str, str]] | None,
    thread_id: str,
) -> list[dict[str, str]]:
    if not audio_path:
        logger.warning("Голосовая запись отсутствует")
        return history or []

    logger.info("Обработка голосовой записи: %s", audio_path)
    try:
        result = process_voice_command(audio_path, thread_id)
    except Exception:
        logger.exception("Ошибка обработки голосовой команды")
        raise

    logger.info("Голосовая команда обработана")
    updated_history = list(history or [])
    updated_history.extend(
        [
            {"role": "user", "content": result.recognized_text},
            {"role": "assistant", "content": result.answer},
        ]
    )
    return updated_history


def create_demo() -> gr.Blocks:
    with gr.Blocks(title="AI-повар") as demo:
        gr.Markdown("# AI-повар\nСпросите о рецепте или попросите помочь с приготовлением.")
        thread_id = gr.State(value=new_thread_id)
        chatbot = gr.Chatbot(
            label="История диалога",
            height=560,
            placeholder="Начните диалог с ассистентом",
        )
        with gr.Row():
            message = gr.Textbox(
                label="Сообщение",
                placeholder="Например: Хочу приготовить борщ",
                lines=2,
                scale=8,
            )
            send = gr.Button("Отправить", variant="primary", scale=1)
        audio = gr.Audio(
            label="Голосовая команда",
            sources=["microphone"],
            type="filepath",
        )
        clear = gr.Button("Очистить чат")

        inputs = [message, chatbot, thread_id]
        outputs = [message, chatbot]
        send.click(respond, inputs=inputs, outputs=outputs)
        message.submit(respond, inputs=inputs, outputs=outputs)
        audio.change(
            respond_from_audio,
            inputs=[audio, chatbot, thread_id],
            outputs=[chatbot],
        )
        clear.click(
            clear_chat,
            inputs=[],
            outputs=[message, chatbot, thread_id],
        )

    return demo


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        force=True,
    )
    from src.agent.nodes import initialize_recipe_agent
    from src.speech_recognition import initialize_speech_recognition

    initialize_speech_recognition()
    initialize_recipe_agent()
    create_demo().launch()


if __name__ == "__main__":
    main()
