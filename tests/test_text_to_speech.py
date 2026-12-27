import logging
import threading
import time

import torch
from scipy.io import wavfile

from src.text_to_speech import (
    TtsManager,
    model,
    normalize_numbers,
    synthesizer,
)


def test_tts_model_is_initialized_once(monkeypatch, tmp_path):
    """Модель загружается только один раз при нескольких вызовах."""
    created = []

    class FakeModel:
        def to(self, device):
            created.append(device)

    class FakeImporter:
        def __init__(self, path):
            assert path.endswith("silero_v5_6_ru.pt")

        def load_pickle(self, package, name):
            assert package == "tts_models"
            assert name == "model"
            return FakeModel()

    monkeypatch.setattr(model, "_model", None)
    monkeypatch.setattr(model.torch.hub, "get_dir", lambda: str(tmp_path))
    monkeypatch.setattr(model.torch.package, "PackageImporter", FakeImporter)
    monkeypatch.setattr(model.Path, "is_file", lambda _: True)
    monkeypatch.setenv("TTS_DEVICE", "cpu")

    first = model.initialize_text_to_speech()
    second = model.initialize_text_to_speech()

    assert first is second
    assert created == ["cpu"]


def test_synthesize_speech_writes_wav(monkeypatch, tmp_path):
    """Синтез нормализует число и записывает WAV с заданной частотой."""
    class FakeModel:
        def apply_tts(self, text, speaker, sample_rate):
            assert text == "Шаг семьдесят два"
            assert speaker == "baya"
            assert sample_rate == 48000
            return torch.zeros(1600)

    monkeypatch.setenv("TTS_ENABLED", "true")
    monkeypatch.setenv("TTS_SPEAKER", "baya")
    monkeypatch.setenv("TTS_SAMPLE_RATE", "48000")
    monkeypatch.setattr(
        synthesizer,
        "initialize_text_to_speech",
        lambda: FakeModel(),
    )
    output_path = tmp_path / "answer.wav"

    result = synthesizer.synthesize_speech(
        " Шаг 72 ",
        output_path=output_path,
    )

    assert result == str(output_path)
    sample_rate, audio = wavfile.read(output_path)
    assert sample_rate == 48000
    assert audio.shape == (1600,)


def test_synthesize_speech_returns_none_when_disabled(monkeypatch):
    """Отключённый TTS не загружает модель."""
    monkeypatch.setenv("TTS_ENABLED", "false")
    monkeypatch.setattr(
        synthesizer,
        "initialize_text_to_speech",
        lambda: (_ for _ in ()).throw(AssertionError("model must not load")),
    )

    assert synthesizer.synthesize_speech("Ответ") is None


def test_normalize_numbers_replaces_integer_with_russian_words():
    """Целое число заменяется русским словесным представлением."""
    assert normalize_numbers("Шаг 72") == "Шаг семьдесят два"


def test_normalize_numbers_replaces_decimal_and_dash_values():
    """Дробное число после тире преобразуется в русскую словесную форму."""
    assert normalize_numbers("Добавьте -2,5 грамма") == (
        "Добавьте две целых пять десятых грамма"
    )


def test_normalize_numbers_keeps_identifiers_and_urls():
    """Числа внутри идентификаторов и URL не изменяются."""
    assert normalize_numbers("Рецепт 123abc и https://example.test/72") == (
        "Рецепт 123abc и https://example.test/72"
    )


def test_tts_manager_returns_request_id_without_waiting():
    """Запуск фонового синтеза не блокирует вызывающий поток."""
    started = threading.Event()
    release = threading.Event()

    def slow_synthesizer(text):
        started.set()
        release.wait(timeout=2)
        return f"{text}.wav"

    manager = TtsManager()
    started_at = time.monotonic()
    request_id = manager.submit("answer", slow_synthesizer)

    assert time.monotonic() - started_at < 0.5
    assert started.wait(timeout=1)
    assert request_id
    release.set()


def test_tts_manager_discards_stale_synthesis():
    """Результат старого запроса отбрасывается после нового запроса."""
    started = threading.Event()
    release = threading.Event()

    def synthesize(text):
        if text == "old":
            started.set()
            release.wait(timeout=2)
        return f"{text}.wav"

    manager = TtsManager()
    old_request_id = manager.submit("old", synthesize)
    assert started.wait(timeout=1)
    new_request_id = manager.submit("new", synthesize)

    assert old_request_id != new_request_id
    assert manager.get_result(old_request_id) is None

    release.set()
    deadline = time.monotonic() + 2
    while time.monotonic() < deadline:
        result = manager.get_result(new_request_id)
        if result is not None:
            break
        time.sleep(0.01)

    assert result == "new.wav"


def test_tts_manager_rejects_late_submit_for_old_request():
    """Поздний запуск старого идентификатора не может стать актуальным."""
    manager = TtsManager()
    old_request_id = manager.begin_request()
    new_request_id = manager.begin_request()

    assert manager.submit(
        "old",
        lambda _: "old.wav",
        request_id=old_request_id,
    ) == old_request_id
    assert manager.submit(
        "new",
        lambda _: "new.wav",
        request_id=new_request_id,
    ) == new_request_id

    deadline = time.monotonic() + 2
    while time.monotonic() < deadline:
        result = manager.get_result(new_request_id)
        if result is not None:
            break
        time.sleep(0.01)

    assert result == "new.wav"
    assert manager.get_result(old_request_id) is None


def test_poll_tts_uses_current_request_when_state_is_stale(monkeypatch):
    """Опрос использует актуальный запрос, даже если UI хранит старый ID."""
    from ui import app

    manager = TtsManager()
    old_request_id = manager.begin_request()
    new_request_id = manager.begin_request()
    manager.submit(
        "new",
        lambda _: "new.wav",
        request_id=new_request_id,
    )
    monkeypatch.setattr(app, "tts_manager", manager)

    deadline = time.monotonic() + 2
    while time.monotonic() < deadline:
        result = app.poll_tts(old_request_id)
        if isinstance(result, str):
            break
        time.sleep(0.01)

    assert result == "new.wav"


def test_ui_keeps_text_when_tts_fails(monkeypatch, caplog):
    """Ошибка TTS не прерывает текстовый ответ интерфейса."""
    from ui import app

    monkeypatch.setattr(
        app,
        "synthesize_speech",
        lambda _: (_ for _ in ()).throw(RuntimeError("test failure")),
    )

    with caplog.at_level(logging.INFO):
        result = app.synthesize_answer("Ответ")

    assert result is None
    assert "Ошибка синтеза ответа ассистента" in caplog.text
