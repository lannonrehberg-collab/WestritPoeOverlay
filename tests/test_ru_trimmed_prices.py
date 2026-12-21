"""Цена по усечённой середине завершённых сделок обменника (0.4.20)."""

from __future__ import annotations

import time

import httpx
import pytest

from aldur_appraiser import netenv
from aldur_appraiser.pricing.ru_prices import (
    SCOUT_LOGS_TTL,
    PriceBook,
    trimmed_scout_price,
)


def _log(price: float, quantity: float = 10.0, day: int = 1) -> dict:
    return {
        "Time": f"2026-12-{day:02d}T00:00:00.0000000Z",
        "Price": price,
        "Quantity": quantity,
    }


def _six(price: float = 1.0, quantity: float = 10.0) -> list[dict]:
    return [_log(price, quantity, day) for day in range(1, 7)]


def test_trimmed_price_drops_cheapest_and_most_expensive_and_weights_by_volume() -> None:
    logs = [
        _log(1, 9999, 1),
        _log(2, 1, 2),
        _log(3, 2, 3),
        _log(4, 3, 4),
        _log(5, 4, 5),
        _log(100, 9999, 6),
    ]

    # Остаются 2, 3, 4, 5 с весами 1, 2, 3, 4: (2+6+12+20) / 10.
    assert trimmed_scout_price(logs) == pytest.approx(4.0)


def test_trimmed_price_uses_only_the_latest_six_reports() -> None:
    logs = [
        _log(1.5, 10, 1),
        _log(1.5, 10, 2),
        _log(1, 10, 3),
        _log(2, 10, 4),
        _log(3, 10, 5),
        _log(4, 10, 6),
        _log(5, 10, 7),
        _log(6, 10, 8),
    ]

    # Если взять все восемь, после отсечения 1 и 6 останутся полуторки и
    # средняя уедет к 2.83. Нужные «последние шесть» дают (2+3+4+5) / 4.
    assert trimmed_scout_price(logs) == pytest.approx(3.5)


def test_trimmed_price_requires_six_reports_and_enough_middle_volume() -> None:
    assert trimmed_scout_price(_six()[:5]) is None

    low_volume = [_log(price, 1, day) for day, price in enumerate(range(1, 7), 1)]
    # В четырёх средних отчётах всего 4 сделки — меньше MIN_TRIMMED_VOLUME.
    assert trimmed_scout_price(low_volume) is None

    enough = [_log(price, 2, day) for day, price in enumerate(range(1, 7), 1)]
    assert trimmed_scout_price(enough) == pytest.approx(3.5)


def test_exchange_price_is_the_trimmed_deal_mean_not_ninja_or_scout_average() -> None:
    # Живые данные 21.12.2026, 06:00 UTC: рунный сплав.
    logs = [
        _log(2.966374, 176, 1),
        _log(6.529337, 216, 2),
        _log(7.190677, 268, 3),
        _log(11.500550, 450, 4),
        _log(12.016248, 385, 5),
        _log(12.613492, 357, 6),
    ]
    book = PriceBook(league="Conquerors of Wraeclast")
    book._book = {"Runic Alloy": 4.884}
    book._scout = {"Runic Alloy": 11.50055}
    book._scout_volume = {"Runic Alloy": 450}
    book._scout_logs = {"Runic Alloy": (time.time(), logs)}

    value = book.exchange_price("Runic Alloy", live=False)

    assert value == pytest.approx(9.9613, abs=0.0001)
    assert value != pytest.approx(4.884)
    assert value != pytest.approx(11.50055)


def test_exchange_item_without_six_reports_has_no_price_and_no_cheap_lot() -> None:
    book = PriceBook(league="Conquerors of Wraeclast")
    book._ids = {"Runic Alloy": "runic-alloy"}
    book._book = {"Runic Alloy": 4.884}
    book._scout = {"Runic Alloy": 11.50055}
    book._scout_volume = {"Runic Alloy": 450}
    book._scout_logs = {"Runic Alloy": (time.time(), _six()[:5])}
    asked: list[str] = []
    book.price_item_trade = lambda name, **_kw: asked.append(name) or 1.0

    assert book.exchange_price("Runic Alloy", live=False) is None
    assert book.price_item("Runic Alloy", live=False) is None
    assert not asked


def test_item_outside_exchange_keeps_the_previous_ninja_price() -> None:
    """Уники и идолы не торгуются в обменнике — для них старый расчёт остаётся."""
    book = PriceBook(league="Conquerors of Wraeclast")
    book._book = {"The Arbiter's Reliquary Key": 123.0}

    assert book.exchange_price("The Arbiter's Reliquary Key", live=False) == 123.0


def test_live_price_downloads_detail_logs_and_reuses_cache(monkeypatch) -> None:
    calls: list[str] = []
    logs = _six()

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        return httpx.Response(200, json={"Text": "Runic Alloy",
                                         "PriceLogs": [None, *logs]})

    def client(**kwargs):
        return httpx.Client(transport=httpx.MockTransport(handler))

    monkeypatch.setattr(netenv, "client", client)
    book = PriceBook(league="Conquerors of Wraeclast")
    book._ids = {"Runic Alloy": "runic-alloy"}
    book._save_cache = lambda: None

    assert book.exchange_price("Runic Alloy") == pytest.approx(1.0)
    assert len(calls) == 1
    assert "/Currencies/runic-alloy" in calls[0]
    assert "Conquerors%20of%20Wraeclast" in calls[0]

    # Свежий кэш: второй показ не дёргает сеть.
    assert book.exchange_price("Runic Alloy") == pytest.approx(1.0)
    assert len(calls) == 1

    # Отчёты старше часа обновляются.
    at, rows = book._scout_logs["Runic Alloy"]
    book._scout_logs["Runic Alloy"] = (at - SCOUT_LOGS_TTL - 1, rows)
    assert book.exchange_price("Runic Alloy") == pytest.approx(1.0)
    assert len(calls) == 2


def test_stale_reports_survive_a_poe2scout_failure(monkeypatch) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("нет сети", request=request)

    def client(**kwargs):
        return httpx.Client(transport=httpx.MockTransport(handler))

    monkeypatch.setattr(netenv, "client", client)
    book = PriceBook(league="Conquerors of Wraeclast")
    book._ids = {"Runic Alloy": "runic-alloy"}
    book._scout_logs = {"Runic Alloy": (time.time() - SCOUT_LOGS_TTL - 1, _six(2.5))}
    book._save_cache = lambda: None

    assert book.exchange_price("Runic Alloy", live=True) == pytest.approx(2.5)


def test_scout_logs_are_saved_and_loaded_with_the_price_cache(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("ALDUR_APPRAISER_DATA_DIR", str(tmp_path))
    book = PriceBook(league="Conquerors of Wraeclast")
    book._book = {"Runic Alloy": 4.884}
    book._scout_logs = {"Runic Alloy": (time.time(), _six(2.5))}
    book._save_cache()

    again = PriceBook(league="Conquerors of Wraeclast")

    assert again._load_cache() is True
    assert again.exchange_price("Runic Alloy", live=False) == pytest.approx(2.5)
