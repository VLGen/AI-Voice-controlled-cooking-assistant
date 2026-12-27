"""Нормализация чисел в русском тексте перед озвучиванием."""

import re

from num2words import num2words


_NUMBER_PATTERN = re.compile(
    # Не преобразовывать числа внутри идентификаторов, URL и десятичных групп.
    r"(?<![\w.,/:])"
    r"(?P<number>-?\d+(?:[.,]\d+)?)"
    r"(?![\w.,])"
)


def normalize_numbers(text: str) -> str:
    """Заменяет числа в тексте на их словесное представление на русском языке.

    Целые числа, десятичные дроби и отрицательные значения преобразуются
    через ``num2words``. Неразборчивые или слишком большие значения
    сохраняются в исходном виде.
    """
    if not text:
        return text

    def replace(match: re.Match[str]) -> str:
        raw_number = match.group("number")
        normalized_number = raw_number.replace(",", ".")
        try:
            # Для целых чисел сохраняется числовая форма без десятичной части.
            number = float(normalized_number)
            # В дробном числе ведущий дефис считается пунктуацией: например,
            # "-2,5" озвучивается как "две целых пять десятых".
            if raw_number.startswith("-") and "." in normalized_number:
                number = abs(number)
            if number.is_integer():
                number = int(number)
            return num2words(number, lang="ru")
        except (OverflowError, TypeError, ValueError):
            return raw_number

    return _NUMBER_PATTERN.sub(replace, text)
