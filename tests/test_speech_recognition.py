import logging
import wave
from types import SimpleNamespace

import pytest

from src.speech_recognition import commands, model, recognizer


def test_speech_model_is_initialized_once(monkeypatch):
    created = []

    class FakeModel:
        def __init__(self, name, device, compute_type):
            created.append((name, device, compute_type))

    monkeypatch.setattr(model, "_model", None)
    monkeypatch.setattr(model, "WhisperModel", FakeModel)
    monkeypatch.setenv("WHISPER_MODEL", "small")
    monkeypatch.setenv("WHISPER_DEVICE", "cpu")
    monkeypatch.setenv("WHISPER_COMPUTE_TYPE", "int8")

    first = model.initialize_speech_recognition()
    second = model.initialize_speech_recognition()

    assert first is second
    assert created == [("small", "cpu", "int8")]


def test_transcribe_audio_joins_segments(monkeypatch, tmp_path):
    audio_path = tmp_path / "command.wav"
    audio_path.write_bytes(b"audio")

    class FakeModel:
        def transcribe(self, path, **options):
            assert path == str(audio_path)
            assert options["language"] == "ru"
            assert options["vad_filter"] is True
            return iter([
                SimpleNamespace(text=" Начать "),
                SimpleNamespace(text=" готовить "),
            ]), SimpleNamespace()

    monkeypatch.setattr(
        recognizer,
        "initialize_speech_recognition",
        lambda: FakeModel(),
    )

    assert recognizer.transcribe_audio(audio_path) == "Начать готовить"


def test_voice_command_is_sent_to_langgraph(monkeypatch):
    from src.agent import graph

    class FakeApp:
        def invoke(self, state, config):
            assert state == {
                "messages": [{"role": "user", "content": "Следующий шаг"}]
            }
            assert config == {"configurable": {"thread_id": "test-thread"}}
            return {
                "messages": [
                    {"role": "user", "content": "Следующий шаг"},
                    {"role": "assistant", "content": "Шаг 2"},
                ]
            }

    monkeypatch.setattr(commands, "transcribe_audio", lambda _: "Следующий шаг")
    monkeypatch.setattr(graph, "app", FakeApp())

    result = commands.process_voice_command("command.wav", "test-thread")

    assert result.recognized_text == "Следующий шаг"
    assert result.answer == "Шаг 2"


def test_ui_logs_voice_processing_error(monkeypatch, caplog):
    """Ошибка распознавания голосовой команды записывается в журнал."""
    from ui import app

    def fail_processing(_audio_path, _thread_id):
        raise RuntimeError("test failure")

    monkeypatch.setattr(app, "process_voice_command", fail_processing)

    with caplog.at_level(logging.INFO), pytest.raises(RuntimeError, match="test failure"):
        app.respond_from_audio(
            "command.wav",
            [],
            "test-thread",
            None,
            True,
        )

    assert "Обработка голосовой записи: command.wav" in caplog.text
    assert "Ошибка обработки голосовой команды" in caplog.text


def test_audio_change_updates_only_chatbot(monkeypatch):
    """Голосовой запрос обновляет чат и запускает отдельный TTS-запрос."""
    from ui import app

    monkeypatch.setattr(
        app,
        "process_voice_command",
        lambda *_: SimpleNamespace(
            recognized_text="Следующий шаг",
            answer="Шаг 2",
        ),
    )
    monkeypatch.setattr(app, "start_tts", lambda *_: "tts-request")

    history, audio_path = app.respond_from_audio(
        "command.wav",
        [],
        "test-thread",
        None,
        True,
    )

    assert history[-2:] == [
        {"role": "user", "content": "Следующий шаг"},
        {"role": "assistant", "content": "Шаг 2"},
    ]
    assert audio_path == "tts-request"

    config = app.create_demo().get_config_file()
    audio_dependencies = [
        dependency
        for dependency in config["dependencies"]
        if dependency["targets"] and dependency["targets"][0][1] == "change"
    ]
    assert len(audio_dependencies) == 2
    processing_dependency = next(
        dependency
        for dependency in audio_dependencies
        if dependency["outputs"] == [4, 3]
    )
    cancel_dependency = next(
        dependency
        for dependency in audio_dependencies
        if dependency["outputs"] == [11, 3]
    )
    assert processing_dependency["inputs"] == [9, 4, 2, 3, 10]
    assert cancel_dependency["inputs"] == [3]


def test_text_response_returns_tts_audio(monkeypatch):
    """Текстовый ответ запускает TTS и возвращает идентификатор запроса."""
    from src.agent import graph
    from ui import app

    class FakeApp:
        def invoke(self, state, config):
            assert state == {
                "messages": [{"role": "user", "content": "Следующий шаг"}]
            }
            assert config == {"configurable": {"thread_id": "test-thread"}}
            return {
                "messages": [
                    {"role": "user", "content": "Следующий шаг"},
                    {"role": "assistant", "content": "Шаг 2"},
                ]
            }

    monkeypatch.setattr(graph, "app", FakeApp())
    monkeypatch.setattr(app, "start_tts", lambda *_: "tts-request")

    message, history, audio_path = app.respond(
        " Следующий шаг ",
        [],
        "test-thread",
        None,
        True,
    )

    assert message == ""
    assert history[-2:] == [
        {"role": "user", "content": "Следующий шаг"},
        {"role": "assistant", "content": "Шаг 2"},
    ]
    assert audio_path == "tts-request"


def test_faster_whisper_can_decode_audio(tmp_path):
    from faster_whisper.audio import decode_audio

    audio_path = tmp_path / "test.wav"
    with wave.open(str(audio_path), "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(16000)
        audio.writeframes(b"\0\0" * 1600)

    decoded = decode_audio(str(audio_path))

    assert decoded.shape == (1600,)
