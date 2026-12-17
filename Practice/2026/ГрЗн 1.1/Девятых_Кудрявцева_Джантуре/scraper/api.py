"""Клиент MediaWiki API: паузы между запросами, повторы при сбоях, продолжение (continue)."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Iterator

USER_AGENT = "MHA-KnowledgeGraph/1.0 (ITMO student project; python-urllib)"
RETRY_HTTP_CODES = {429, 500, 502, 503, 504}


class MediaWikiError(RuntimeError):
    pass


class MediaWikiClient:
    def __init__(self, api_url: str, delay: float = 1.0, retries: int = 5, timeout: float = 60.0):
        self.api_url = api_url
        self.delay = delay
        self.retries = retries
        self.timeout = timeout
        self._last_request = 0.0
        self.requests_made = 0

    def _sleep_until_allowed(self) -> None:
        wait = self.delay - (time.monotonic() - self._last_request)
        if wait > 0:
            time.sleep(wait)
        self._last_request = time.monotonic()

    def get(self, params: dict) -> dict:
        """Один GET-запрос к api.php. maxlag просит сервер отказать, если он перегружен."""
        params = {"format": "json", "formatversion": "2", "maxlag": "5", **params}
        url = self.api_url + "?" + urllib.parse.urlencode(params)
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        last_error: Exception | None = None
        for attempt in range(self.retries):
            self._sleep_until_allowed()
            self.requests_made += 1
            try:
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    data = json.load(response)
            except urllib.error.HTTPError as e:
                if e.code not in RETRY_HTTP_CODES:
                    raise
                last_error = e
                retry_after = e.headers.get("Retry-After") if e.headers else None
                time.sleep(float(retry_after) if retry_after and retry_after.isdigit() else 2 ** attempt * 2)
                continue
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                last_error = e
                time.sleep(2 ** attempt * 2)
                continue
            if "error" in data:
                if data["error"].get("code") == "maxlag":
                    last_error = MediaWikiError("maxlag")
                    time.sleep(5)
                    continue
                raise MediaWikiError(f"{data['error'].get('code')}: {data['error'].get('info')}")
            return data
        raise MediaWikiError(f"Не удалось выполнить запрос после {self.retries} попыток: {last_error}")

    def query(self, **params) -> Iterator[dict]:
        """action=query со всеми страницами продолжения подряд."""
        continuation: dict = {}
        while True:
            data = self.get({"action": "query", **params, **continuation})
            yield data
            if "continue" not in data:
                return
            continuation = data["continue"]
