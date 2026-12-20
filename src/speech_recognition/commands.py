import logging
from dataclasses import dataclass
from pathlib import Path

from src.speech_recognition.recognizer import transcribe_audio

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class VoiceCommandResult:
    recognized_text: str
    answer: str


def process_text_command(text: str, thread_id: str) -> VoiceCommandResult:
    """Распознавание текста команды и передача ее в LangGraph для получения ответа."""
    command = text.strip()
    if not command:
        logger.error("Пустая текстовая команда")
        raise ValueError("Текст команды не может быть пустым")

    logger.info("Передача команды в LangGraph: %s", command)
    from src.agent.graph import app

    result = app.invoke(
        {"messages": [{"role": "user", "content": command}]},
        config={"configurable": {"thread_id": thread_id}},
    )
    last_message = result["messages"][-1]
    if last_message.get("role") != "assistant":
        logger.error("LangGraph не вернул ответ ассистента")
        raise RuntimeError("LangGraph не вернул ответ ассистента")

    logger.info("Ответ LangGraph получен")
    return VoiceCommandResult(
        recognized_text=command,
        answer=last_message["content"],
    )


def process_voice_command(
    audio_path: str | Path,
    thread_id: str,
) -> VoiceCommandResult:
    """Распознавание речи и передача полученной команды в LangGraph."""
    logger.info("Получена голосовая команда: %s", audio_path)
    recognized_text = transcribe_audio(audio_path)
    if not recognized_text:
        logger.error("Речь не распознана")
        raise ValueError("Речь не распознана")

    return process_text_command(recognized_text, thread_id)
