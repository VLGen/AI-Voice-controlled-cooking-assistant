"""Gradio-интерфейс чат-ассистента с фоновым озвучиванием ответов."""

import logging
from uuid import uuid4

import gradio as gr

from src.speech_recognition import process_voice_command
from src.text_to_speech import TtsManager, synthesize_speech

logger = logging.getLogger(__name__)
tts_manager = TtsManager()


def new_thread_id() -> str:
    """Создаёт новый идентификатор пользовательской сессии."""
    return str(uuid4())


def respond(
    message: str,
    history: list[dict[str, str]] | None,
    thread_id: str,
    tts_request_id: str | None,
    tts_enabled: bool,
) -> tuple[str, list[dict[str, str]], str | None]:
    """Обрабатывает текстовую команду и запускает её фоновое озвучивание.

    В начале обработки отменяется предыдущий TTS-запрос. Возвращаемый
    идентификатор передаётся в таймер, который опрашивает готовый WAV-файл.
    """
    request_id = tts_manager.begin_request()
    message = message.strip()
    if not message:
        return "", history or [], None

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
    return "", updated_history, start_tts(
        answer,
        tts_enabled,
        request_id,
    )


def clear_chat() -> tuple[
    str,
    list[dict[str, str]],
    str,
    None,
    None,
]:
    """Очищает чат, создаёт новую сессию и отменяет текущее озвучивание."""
    tts_manager.cancel()
    return "", [], new_thread_id(), None, None


def synthesize_answer(text: str) -> str | None:
    """Синтезирует ответ без прерывания текстового интерфейса при ошибке."""
    try:
        return synthesize_speech(text)
    except Exception:
        logger.exception("Ошибка синтеза ответа ассистента")
        return None


def start_tts(
    text: str,
    enabled: bool,
    request_id: str | None = None,
) -> str | None:
    """Запускает фоновый синтез для уже созданного идентификатора запроса."""
    if not enabled:
        if request_id is not None:
            tts_manager.cancel(request_id)
        return None
    try:
        return tts_manager.submit(
            text,
            synthesize_speech,
            request_id=request_id,
        )
    except Exception:
        logger.exception("Ошибка запуска синтеза ответа ассистента")
        return None


def cancel_tts(request_id: str | None) -> tuple[None, object]:
    """Отменяет TTS и очищает аудиокомпонент перед новым ответом."""
    tts_manager.cancel(request_id)
    return None, gr.skip()


def poll_tts(request_id: str | None):
    """Возвращает готовый WAV текущего запроса или пропускает обновление."""
    if not request_id:
        return gr.skip()
    audio_path = tts_manager.get_current_result()
    if audio_path is None:
        return gr.skip()
    return audio_path


def respond_from_audio(
    audio_path: str | None,
    history: list[dict[str, str]] | None,
    thread_id: str,
    tts_request_id: str | None,
    tts_enabled: bool,
) -> tuple[list[dict[str, str]], str | None]:
    """Распознаёт голосовую команду и запускает её фоновое озвучивание."""
    request_id = tts_manager.begin_request()
    if not audio_path:
        logger.warning("Голосовая запись отсутствует")
        return history or [], None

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
    return updated_history, start_tts(
        result.answer,
        tts_enabled,
        request_id,
    )


def create_demo() -> gr.Blocks:
    """Создаёт Gradio-интерфейс с чатом, голосовым вводом и TTS."""
    with gr.Blocks(title="AI-повар") as demo:
        gr.Markdown("# AI-повар\nСпросите о рецепте или попросите помочь с приготовлением.")
        thread_id = gr.State(value=new_thread_id)
        tts_request_id = gr.State(value=None)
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
        tts_enabled = gr.Checkbox(
            label="Озвучивать ответы",
            value=True,
        )
        assistant_audio = gr.Audio(
            label="Ответ ассистента",
            type="filepath",
            autoplay=True,
        )
        clear = gr.Button("Очистить чат")

        # Таймер опрашивает менеджер без блокировки пользовательского интерфейса.
        tts_timer = gr.Timer(value=0.5)
        inputs = [
            message,
            chatbot,
            thread_id,
            tts_request_id,
            tts_enabled,
        ]
        outputs = [message, chatbot, tts_request_id]
        send.click(respond, inputs=inputs, outputs=outputs)
        message.submit(respond, inputs=inputs, outputs=outputs)
        # Отмена выполняется отдельно от обработки ответа, чтобы старое аудио
        # исчезало сразу после отправки нового сообщения.
        gr.on(
            triggers=[send.click, message.submit],
            fn=cancel_tts,
            inputs=[tts_request_id],
            outputs=[assistant_audio, tts_request_id],
        )
        audio.change(
            respond_from_audio,
            inputs=[
                audio,
                chatbot,
                thread_id,
                tts_request_id,
                tts_enabled,
            ],
            outputs=[chatbot, tts_request_id],
        )
        # Голосовая команда также отменяет предыдущий ответ до распознавания речи.
        gr.on(
            triggers=[audio.change],
            fn=cancel_tts,
            inputs=[tts_request_id],
            outputs=[assistant_audio, tts_request_id],
        )
        tts_timer.tick(
            poll_tts,
            inputs=[tts_request_id],
            outputs=[assistant_audio],
        )
        clear.click(
            clear_chat,
            inputs=[],
            outputs=[
                message,
                chatbot,
                thread_id,
                tts_request_id,
                assistant_audio,
            ],
        )

    return demo


def main() -> None:
    """Инициализирует ресурсы и запускает Gradio-приложение."""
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
