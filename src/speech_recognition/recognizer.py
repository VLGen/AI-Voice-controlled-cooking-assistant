import os
import logging
from pathlib import Path

from src.speech_recognition.model import initialize_speech_recognition

logger = logging.getLogger(__name__)


def transcribe_audio(audio_path: str | Path) -> str:
    """Распознавание речи из аудиофайла и возврат распознанного текста."""
    path = Path(audio_path)
    if not path.is_file():
        logger.error("Аудиофайл не найден: %s", path)
        raise FileNotFoundError(f"Аудиофайл не найден: {path}")

    logger.info("Начало распознавания аудиофайла: %s", path)
    model = initialize_speech_recognition()
    segments, _ = model.transcribe(
        str(path),
        language=os.getenv("WHISPER_LANGUAGE", "ru"),
        task="transcribe",
        beam_size=5,
        vad_filter=True,
    )
    text = " ".join(segment.text.strip() for segment in segments).strip()
    logger.info("Распознанный текст: %s", text)
    return text
