"""Синтез текста в WAV-файл с использованием локальной модели Silero."""

import os
import tempfile
from pathlib import Path
from uuid import uuid4

from scipy.io import wavfile

from src.text_to_speech.model import initialize_text_to_speech
from src.text_to_speech.normalization import normalize_numbers


def _is_tts_enabled() -> bool:
    """Проверяет, включён ли TTS через переменную окружения."""
    value = os.getenv("TTS_ENABLED", "true").strip().casefold()
    return value not in {"0", "false", "no", "off"}


def synthesize_speech(
    text: str,
    output_path: str | Path | None = None,
) -> str | None:
    """Синтезирует нормализованный текст в WAV-файл.

    Возвращает путь к готовому файлу либо ``None``, если TTS выключен,
    текст пуст или синтез не требуется.
    """
    if not _is_tts_enabled():
        return None

    # Числа заменяются словами до передачи текста в Silero.
    text = normalize_numbers(text.strip())
    if not text:
        return None

    model = initialize_text_to_speech()
    speaker = os.getenv("TTS_SPEAKER", "baya")
    sample_rate = int(os.getenv("TTS_SAMPLE_RATE", "48000"))
    audio = model.apply_tts(
        text=text,
        speaker=speaker,
        sample_rate=sample_rate,
    )

    # Для обычного вызова используется временный каталог и уникальное имя.
    if output_path is None:
        output_dir = Path(tempfile.gettempdir()) / "ai-cook-tts"
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = output_dir / f"{uuid4().hex}.wav"
    else:
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

    wavfile.write(
        str(output_path),
        sample_rate,
        audio.detach().cpu().numpy(),
    )
    return str(output_path)
