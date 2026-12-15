"""Опциональный стриминговый движок GigaAM (официальный gigaam, vendored).

Используется только при GIGAAM_STREAM=1. Даёт непрерывное распознавание
пакетами по ~1 с: инференс раскладывается на время речи, а не выполняется
одним блокирующим вызовом после паузы. Если официальный пакет/модель
недоступны, create_stream_engine() вернёт None — вызывающий код обязан
продолжить обычным батчевым путём.
"""

import os
from typing import Optional

import numpy as np
import torch


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, str(default)))
    except (TypeError, ValueError):
        return default


class StreamEngine:
    """Тонкая обёртка над gigaam.GigaAMStreaming.

    Текст копится по дельтам: официальный transcribe_partial() возвращает
    только новый суффикс расшифровки, поэтому склейка даёт полный текст
    фразы. По умолчанию текст печатается один раз в конце фразы — поведение
    интерфейса не меняется, исчезает только «мёртвое окно».
    """

    def __init__(self, model, head: Optional[str] = None):
        self.model = model
        self.head = head or os.environ.get("GIGAAM_STREAM_HEAD", "e2e")
        self.context_ms = int(getattr(model, "future_context_ms", 640))
        self._parts = []
        self.active = False

    def _text(self, result) -> str:
        if not isinstance(result, dict):
            return getattr(result, "text", "") or ""
        if self.head in result:
            return getattr(result[self.head], "text", "") or ""
        first = next(iter(result.values()))
        return getattr(first, "text", "") or ""

    def start(self) -> None:
        """Начать новую фразу."""
        self.model.reset_state()
        self._parts = []
        self.active = True

    def feed(self, packet) -> str:
        """Скормить очередной пакет аудио 16 кГц; вернуть новый текст."""
        if not self.active:
            return ""
        x = np.asarray(packet, dtype=np.float32).reshape(-1)
        if x.size == 0:
            return ""
        tensor = torch.from_numpy(np.ascontiguousarray(x))
        text = self._text(self.model.transcribe_partial(tensor))
        if text:
            self._parts.append(text)
        return text

    def finish(self) -> str:
        """Завершить фразу и вернуть весь накопленный текст."""
        if self.active:
            text = self._text(self.model.flush())
            if text:
                self._parts.append(text)
            self.active = False
        result = "".join(self._parts).strip()
        self._parts = []
        return result

    def reset(self) -> None:
        """Сбросить состояние, не печатая накопленное (мьют/сбой)."""
        try:
            self.model.reset_state()
        except Exception:
            pass
        self._parts = []
        self.active = False


def create_stream_engine(cache_dir: str, model_name: str = "v4_rnnt") -> Optional[StreamEngine]:
    """Попытаться создать стриминговый движок; None при любой проблеме."""
    try:
        import gigaam
    except Exception as exc:  # нет пакета/зависимостей
        print(f"Стриминг недоступен (импорт gigaam): {exc}")
        return None
    try:
        model = gigaam.load_model(
            model_name,
            device="cpu",
            fp16_encoder=False,
            download_root=cache_dir,
            streaming=True,
            future_context_ms=_env_int("GIGAAM_STREAM_CONTEXT_MS", 640),
        )
        return StreamEngine(model)
    except Exception as exc:
        print(f"Стриминг недоступен (загрузка модели): {exc}")
        return None
