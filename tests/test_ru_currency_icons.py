"""Регрессия: значки валют снова скачиваются из справочника цен."""

from types import SimpleNamespace

from aldur_appraiser import netenv, ru_app


def _response(content: bytes, content_type: str = "image/webp", status: int = 200):
    return SimpleNamespace(
        content=content,
        status_code=status,
        headers={"content-type": content_type},
    )


def test_absolute_poe_ninja_icon_url_is_not_prefixed(tmp_path, monkeypatch) -> None:
    """poe.ninja отдаёт полную ссылку на webp, её нельзя склеивать с ICON_BASE.

    Раньше к ней приклеивался https://web.poecdn.com, запрос не доходил до
    сервера, и runtime\\icons оставался пустым — в плашках был текст «ex».
    """
    monkeypatch.setattr(ru_app, "config_dir", lambda: tmp_path)
    url = ("https://assets.poe.ninja/poe2/items/stackablecurrency/"
           "currencyaddmodtorare.webp")
    seen: list[str] = []

    def fake_get(target: str, **kwargs):
        seen.append(target)
        return _response(b"fake-webp-bytes")

    monkeypatch.setattr(netenv, "get", fake_get)

    ru_app.ensure_icons({"exalted": url})

    assert seen == [url]
    icon = tmp_path / "icons" / "exalted.png"
    assert icon.read_bytes() == b"fake-webp-bytes"


def test_relative_icon_path_keeps_poecdn_base(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(ru_app, "config_dir", lambda: tmp_path)
    path = "/gen/image/currency/divine.png"
    seen: list[str] = []

    def fake_get(target: str, **kwargs):
        seen.append(target)
        return _response(b"png-bytes", "image/png")

    monkeypatch.setattr(netenv, "get", fake_get)

    ru_app.ensure_icons({"divine": path})

    assert seen == [ru_app.ICON_BASE + path]
    assert (tmp_path / "icons" / "divine.png").read_bytes() == b"png-bytes"


def test_non_image_response_is_not_cached(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(ru_app, "config_dir", lambda: tmp_path)

    def fake_get(target: str, **kwargs):
        return _response(b"<html>blocked</html>", "text/html")

    monkeypatch.setattr(netenv, "get", fake_get)

    ru_app.ensure_icons({"chaos": "https://assets.poe.ninja/poe2/items/chaos.webp"})

    assert not (tmp_path / "icons" / "chaos.png").exists()


def test_existing_icon_is_not_downloaded_again(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(ru_app, "config_dir", lambda: tmp_path)
    icon = tmp_path / "icons" / "mirror.png"
    icon.parent.mkdir(parents=True)
    icon.write_bytes(b"already-there")

    def fake_get(target: str, **kwargs):
        raise AssertionError("существующий значок не должен скачиваться заново")

    monkeypatch.setattr(netenv, "get", fake_get)

    ru_app.ensure_icons({"mirror": "https://assets.poe.ninja/poe2/items/mirror.webp"})

    assert icon.read_bytes() == b"already-there"
