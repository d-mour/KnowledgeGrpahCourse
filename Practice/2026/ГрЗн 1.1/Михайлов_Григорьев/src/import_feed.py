"""Read an explicitly configured publisher or partner HTTPS export."""

import json
import os
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from sources import SourceError, SourceResponse, normalize_rows

MAX_BYTES = 8 * 1024 * 1024
SCOPE = "petrogradsky-district"


def feed_url(platform: str) -> str:
    return os.environ.get(f"RENTAL_{platform.upper()}_FEED_URL", "").strip()


def parse_feed(data: bytes, platform: str) -> SourceResponse:
    try:
        document = json.loads(data)
    except (UnicodeError, ValueError) as error:
        raise SourceError("Экспорт не является корректным JSON") from error
    if (
        not isinstance(document, dict)
        or document.get("platform") != platform
        or document.get("scope") != SCOPE
        or not isinstance(document.get("complete"), bool)
        or not isinstance(document.get("rows"), list)
    ):
        raise SourceError("Не совпадает площадка, область или формат экспорта")

    raw = document["rows"]
    if any(
        not isinstance(row, dict)
        or any(not isinstance(value, str) for value in row.values())
        for row in raw
    ):
        raise SourceError("Поля карточки в экспорте должны быть строками")

    rows, rejected = normalize_rows(raw, platform)
    errors = [f"{row.get('source_id', '?')}: {reason}" for row, reason in rejected]
    return SourceResponse(
        platform,
        rows,
        document["complete"] and not errors,
        "разрешённый онлайн-экспорт района",
        errors,
    )


def fetch(platform: str, url: str) -> SourceResponse:
    address = urlsplit(url)
    if address.scheme != "https" or not address.hostname or address.username:
        raise SourceError("Для онлайн-экспорта нужен HTTPS URL без учётных данных")
    request = Request(
        url, headers={"Accept": "application/json", "User-Agent": "RentalKG/1.0"}
    )
    try:
        with urlopen(request, timeout=20) as response:
            if urlsplit(response.geturl()).scheme != "https":
                raise SourceError("Экспорт перенаправил запрос на незащищённый адрес")
            data = response.read(MAX_BYTES + 1)
    except HTTPError as error:
        raise SourceError(f"Онлайн-экспорт вернул HTTP {error.code}") from error
    except (OSError, URLError) as error:
        raise SourceError("Не удалось получить онлайн-экспорт") from error
    if len(data) > MAX_BYTES:
        raise SourceError("Онлайн-экспорт превышает лимит размера")
    return parse_feed(data, platform)
