"""Thin CoinGecko API client for the Long-Tail Breakout Radar.

Reads the API key from the COINGECKO_API_KEY environment variable only.
The key is never logged, printed, or written to disk by this module.

Base URL defaults to the Pro endpoint (Analyst plan key):
    https://pro-api.coingecko.com/api/v3
with the key sent as the `x-cg-pro-api-key` header.

Analyst plan budget: 500k calls, 500 requests/minute. The client keeps a
conservative minimum interval between calls anyway (default 0.15 s) and
retries 429 / 5xx responses with exponential backoff.

Data by CoinGecko API.
"""

from __future__ import annotations

import os
import time

import requests

DEFAULT_BASE = "https://pro-api.coingecko.com/api/v3"
NETWORK = "solana"


class CoinGeckoError(RuntimeError):
    pass


class CoinGeckoClient:
    def __init__(self, api_key: str | None = None, base_url: str | None = None,
                 min_interval: float = 0.15, timeout: float = 30.0,
                 max_retries: int = 4):
        self.api_key = api_key if api_key is not None else os.environ.get("COINGECKO_API_KEY", "")
        if not self.api_key:
            raise CoinGeckoError(
                "COINGECKO_API_KEY is not set. Put it in the environment "
                "(locally: export it from the private credential file); "
                "never hardcode it or commit it.")
        self.base_url = (base_url or os.environ.get("COINGECKO_API_BASE")
                         or DEFAULT_BASE).rstrip("/")
        self.min_interval = min_interval
        self.timeout = timeout
        self.max_retries = max_retries
        self.calls_made = 0
        self._last_call = 0.0
        self._session = requests.Session()
        self._session.headers.update({
            "x-cg-pro-api-key": self.api_key,
            "accept": "application/json",
        })

    # -- low level ------------------------------------------------------
    def get(self, path: str, params: dict | None = None) -> dict:
        url = self.base_url + path
        backoff = 1.0
        last_exc: Exception | None = None
        for attempt in range(self.max_retries):
            wait = self.min_interval - (time.monotonic() - self._last_call)
            if wait > 0:
                time.sleep(wait)
            try:
                resp = self._session.get(url, params=params, timeout=self.timeout)
            except requests.RequestException as exc:  # network hiccup
                last_exc = exc
                time.sleep(backoff)
                backoff *= 2
                continue
            finally:
                self._last_call = time.monotonic()
            self.calls_made += 1
            if resp.status_code == 200:
                return resp.json()
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < self.max_retries - 1:
                time.sleep(backoff)
                backoff *= 2
                continue
            raise CoinGeckoError(f"GET {path} -> HTTP {resp.status_code}")
        raise CoinGeckoError(f"GET {path} failed after retries: {last_exc}")

    # -- onchain (GeckoTerminal data via CoinGecko) ----------------------
    def trending_pools(self, page: int = 1) -> dict:
        return self.get(f"/onchain/networks/{NETWORK}/trending_pools",
                        {"include": "base_token,quote_token", "page": page})

    def new_pools(self, page: int = 1) -> dict:
        return self.get(f"/onchain/networks/{NETWORK}/new_pools",
                        {"include": "base_token,quote_token", "page": page})

    def top_pools_by_volume(self, page: int = 1) -> dict:
        return self.get(f"/onchain/networks/{NETWORK}/pools",
                        {"sort": "h24_volume_usd_desc",
                         "include": "base_token,quote_token", "page": page})

    def token_info(self, token_address: str) -> dict:
        """Holder distribution, gt_score, honeypot / mint / freeze flags."""
        return self.get(f"/onchain/networks/{NETWORK}/tokens/{token_address}/info")
