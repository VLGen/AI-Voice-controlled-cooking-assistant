"""Фоновое управление синтезом речи и защитой от устаревших ответов."""

import logging
import threading
from concurrent.futures import Future, ThreadPoolExecutor
from collections.abc import Callable
from uuid import uuid4

logger = logging.getLogger(__name__)


class TtsManager:
    """Управляет одним актуальным фоновым запросом синтеза речи.

    Новый запрос отменяет предыдущий. Если старый синтез уже запущен, его
    результат всё равно отбрасывается по идентификатору запроса.
    """

    def __init__(self, max_workers: int = 1) -> None:
        """Создаёт менеджер с однопоточной очередью синтеза."""
        self._executor = ThreadPoolExecutor(
            max_workers=max_workers,
            thread_name_prefix="tts",
        )
        self._lock = threading.Lock()
        self._current_request_id: str | None = None
        self._futures: dict[str, Future[str | None]] = {}

    def submit(
        self,
        text: str,
        synthesizer: Callable[[str], str | None],
        request_id: str | None = None,
    ) -> str:
        """Запускает синтез и возвращает идентификатор запроса.

        Если передан идентификатор, созданный методом ``begin_request``,
        поздний запуск для старого идентификатора игнорируется.
        """
        with self._lock:
            if request_id is None:
                request_id = uuid4().hex
                self._cancel_current_locked()
                self._current_request_id = request_id
            elif request_id != self._current_request_id:
                return request_id

            future = self._executor.submit(synthesizer, text)
            self._futures[request_id] = future
        future.add_done_callback(
            lambda completed, rid=request_id: self._future_done(
                rid,
                completed,
            )
        )
        return request_id

    def begin_request(self) -> str:
        """Начинает новую пользовательскую команду и отменяет предыдущую."""
        request_id = uuid4().hex
        with self._lock:
            self._cancel_current_locked()
            self._current_request_id = request_id
        return request_id

    def cancel(self, request_id: str | None = None) -> None:
        """Отменяет текущий запрос или указанный актуальный запрос."""
        with self._lock:
            if request_id is None:
                request_id = self._current_request_id
            if request_id is None or request_id != self._current_request_id:
                return
            self._cancel_current_locked()

    def get_result(self, request_id: str) -> str | None:
        """Возвращает готовый WAV только для актуального запроса."""
        with self._lock:
            if request_id != self._current_request_id:
                return None

            future = self._futures.get(request_id)
            if future is None or not future.done():
                return None

            self._current_request_id = None
            self._futures.pop(request_id, None)

        try:
            return future.result()
        except Exception:
            logger.exception("Ошибка фонового синтеза речи")
            return None

    def get_current_result(self) -> str | None:
        """Возвращает готовый WAV текущего запроса, если он завершён."""
        with self._lock:
            request_id = self._current_request_id
        if request_id is None:
            return None
        return self.get_result(request_id)

    def _cancel_current_locked(self) -> None:
        """Отменяет текущий запрос; вызывается только при установленной блокировке."""
        request_id = self._current_request_id
        if request_id is None:
            return

        future = self._futures.get(request_id)
        if future is not None:
            future.cancel()
        self._current_request_id = None

    def _future_done(
        self,
        request_id: str,
        future: Future[str | None],
    ) -> None:
        """Удаляет данные завершённого устаревшего запроса."""
        with self._lock:
            if request_id != self._current_request_id:
                self._futures.pop(request_id, None)
