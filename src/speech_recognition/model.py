import os
import logging
import threading
from pathlib import Path

from dotenv import load_dotenv
from faster_whisper import WhisperModel

logger = logging.getLogger(__name__)

_env_path = Path(__file__).resolve().parents[2] / ".env"
load_dotenv(dotenv_path=_env_path)

_model: WhisperModel | None = None
_model_lock = threading.Lock()


def initialize_speech_recognition() -> WhisperModel:
    """Загрузка модели распознавания речи единожды при запуске приложения."""
    global _model

    if _model is None:
        with _model_lock:
            if _model is None:
                logger.info(
                    "Загрузка модели Whisper: model=%s, device=%s, compute_type=%s",
                    os.getenv("WHISPER_MODEL", "small"),
                    os.getenv("WHISPER_DEVICE", "cpu"),
                    os.getenv("WHISPER_COMPUTE_TYPE", "int8"),
                )
                _model = WhisperModel(
                    os.getenv("WHISPER_MODEL", "small"),
                    device=os.getenv("WHISPER_DEVICE", "cpu"),
                    compute_type=os.getenv("WHISPER_COMPUTE_TYPE", "int8"),
                )
                logger.info("Модель Whisper загружена")

    return _model
