"""Ленивая загрузка и кэширование локальной модели Silero TTS."""

import logging
import os
import threading
from pathlib import Path

import torch
from dotenv import load_dotenv

logger = logging.getLogger(__name__)

_env_path = Path(__file__).resolve().parents[2] / ".env"
load_dotenv(dotenv_path=_env_path)

_model = None
_model_lock = threading.Lock()
_MODEL_URL = "https://models.silero.ai/models/tts/ru/v5_6_ru.pt"


def initialize_text_to_speech():
    """Загружает модель Silero ``v5_6_ru`` один раз при первом синтезе речи.

    Файл модели хранится в кэше Torch Hub. При отсутствии файла он
    загружается с официального URL, после чего модель переносится на устройство
    из переменной окружения ``TTS_DEVICE``.
    """
    global _model

    if _model is None:
        with _model_lock:
            if _model is None:
                device = os.getenv("TTS_DEVICE", "cpu")
                logger.info(
                    "Загрузка модели Silero TTS: model=v5_6_ru, device=%s",
                    device,
                )
                # Используем отдельный кэш проекта внутри стандартного каталога Torch Hub.
                cache_dir = Path(torch.hub.get_dir()) / "checkpoints"
                cache_dir.mkdir(parents=True, exist_ok=True)
                model_path = cache_dir / "silero_v5_6_ru.pt"
                if not model_path.is_file():
                    torch.hub.download_url_to_file(
                        _MODEL_URL,
                        str(model_path),
                        progress=True,
                    )
                importer = torch.package.PackageImporter(str(model_path))
                model = importer.load_pickle("tts_models", "model")
                model.to(device)
                _model = model
                logger.info("Модель Silero TTS загружена")

    return _model
