"""Регрессия: подсказка под панелью не должна стать строкой награды."""

from aldur_appraiser.ru_app import drop_misaligned_tail


def _box(x0: float, top: float, x1: float, bottom: float) -> tuple[float, ...]:
    return (x0, top, x1, bottom)


def _rewards(count: int) -> list[tuple[str, tuple[float, ...]]]:
    return [
        (f"награда {index}", _box(300, 60 + index * 63, 489, 84 + index * 63))
        for index in range(count)
    ]


def test_shifted_hint_below_reward_list_is_dropped() -> None:
    """Подсказка ниже списка и правее колонки наград — не награда.

    Снимок 2560x1440: десять строк заканчиваются на x=489 в области чтения,
    а «Разместите взрывны…» — на x=645. Эта строка попадала в список, считалась
    бонусной и сдвигала общую колонку цен вправо.
    """
    pairs = _rewards(10)
    hint = ("Разместите взрывны", _box(390, 895, 645, 922))

    result = drop_misaligned_tail([*pairs, hint], roi_width=645)

    assert result == pairs


def test_unknown_reward_aligned_with_the_list_is_kept() -> None:
    """Неизвестная награда в колонке — часть списка, даже если она внизу."""
    pairs = _rewards(3)
    bonus = ("Неизвестная награда", _box(300, 465, 489, 489))

    result = drop_misaligned_tail([*pairs, bonus], roi_width=645)

    assert result == [*pairs, bonus]


def test_short_ocr_box_of_aligned_bonus_is_kept() -> None:
    """Количество могло не попасть в рамку: укороченная строка не вылетает."""
    pairs = _rewards(3)
    bonus = ("Бонусная награда", _box(300, 465, 430, 489))

    result = drop_misaligned_tail([*pairs, bonus], roi_width=645)

    assert result == [*pairs, bonus]


def test_shifted_line_inside_even_list_is_not_cut() -> None:
    """Без отрыва от списка строку не трогаем: это может быть особенность OCR."""
    pairs = _rewards(3)
    shifted = ("Разместите взрывны", _box(390, 249, 645, 273))

    result = drop_misaligned_tail([*pairs, shifted], roi_width=645)

    assert result == [*pairs, shifted]


def test_tail_without_boxes_is_not_cut() -> None:
    pairs = [("a", _box(300, 60, 489, 84)), ("b", None), ("c", _box(300, 186, 489, 210))]

    assert drop_misaligned_tail(pairs, roi_width=645) == pairs
