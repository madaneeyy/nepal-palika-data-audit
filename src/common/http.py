"""A polite HTTP session: descriptive User-Agent, retries with backoff, and a minimum
delay between requests so public APIs (Wikidata, Wikipedia, Overpass) are not hammered."""

import time

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from src.common.config import USER_AGENT


class PoliteSession:
    def __init__(self, min_interval: float = 1.0, timeout: int = 180):
        self.min_interval = min_interval
        self.timeout = timeout
        self._last = 0.0
        self.session = requests.Session()
        self.session.headers["User-Agent"] = USER_AGENT
        retry = Retry(
            total=5,
            backoff_factor=2,
            status_forcelist=(429, 500, 502, 503, 504),
            allowed_methods=("GET", "POST"),
            respect_retry_after_header=True,
        )
        self.session.mount("https://", HTTPAdapter(max_retries=retry))

    def _wait(self) -> None:
        elapsed = time.monotonic() - self._last
        if elapsed < self.min_interval:
            time.sleep(self.min_interval - elapsed)
        self._last = time.monotonic()

    def get(self, url: str, **kwargs) -> requests.Response:
        self._wait()
        resp = self.session.get(url, timeout=self.timeout, **kwargs)
        resp.raise_for_status()
        return resp

    def post(self, url: str, **kwargs) -> requests.Response:
        self._wait()
        resp = self.session.post(url, timeout=self.timeout, **kwargs)
        resp.raise_for_status()
        return resp
