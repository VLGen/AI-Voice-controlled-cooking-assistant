"""Публичный API модуля преобразования текста в речь."""

from src.text_to_speech.manager import TtsManager
from src.text_to_speech.model import initialize_text_to_speech
from src.text_to_speech.normalization import normalize_numbers
from src.text_to_speech.synthesizer import synthesize_speech

__all__ = [
    "TtsManager",
    "initialize_text_to_speech",
    "normalize_numbers",
    "synthesize_speech",
]
