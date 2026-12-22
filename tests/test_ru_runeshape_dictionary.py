"""Новые руны Алдура из каталога рунотворческих комбинаций."""

from aldur_appraiser.localize import parse_line, ru_to_en

NEW_RUNES = {
    "Древняя руна клинков": "Ancient Rune of Blades",
    "Древняя руна извлечения": "Ancient Rune of Extraction",
    "Древняя руна механизма": "Ancient Rune of Mechanism",
    "Руна освобождения": "Rune of Liberation",
}


def test_new_aldur_runes_are_in_the_dictionary():
    mapping = ru_to_en()
    for ru_name, en_name in NEW_RUNES.items():
        assert mapping[ru_name] == en_name


def test_new_aldur_runes_parse_from_the_reward_panel():
    for ru_name, en_name in NEW_RUNES.items():
        reward = parse_line(f"{ru_name} (1)")
        assert reward is not None
        assert reward.ru_name == ru_name
        assert reward.en_name == en_name
        assert reward.qty == 1
