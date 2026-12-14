"""Serves recorded provider responses through the real HttpClient, without the network."""

import json
from pathlib import Path
from typing import Any

import httpx

from core.http_client import HttpClient

FIXTURES_DIR = Path(__file__).resolve().parent.parent / "fixtures"


def load_fixture(relative_path: str) -> Any:
    return json.loads((FIXTURES_DIR / relative_path).read_text(encoding="utf-8"))


class FakeServer:
    """Answers every request with one JSON body and status, and keeps the requests."""

    def __init__(self, body: Any, status_code: int = 200) -> None:
        self.body = body
        self.status_code = status_code
        self.requests: list[httpx.Request] = []

    def http_client(self) -> HttpClient:
        def handle(request: httpx.Request) -> httpx.Response:
            self.requests.append(request)
            return httpx.Response(self.status_code, json=self.body)

        return HttpClient(
            client=httpx.Client(transport=httpx.MockTransport(handle)), sleep=lambda _: None
        )

    @property
    def last_params(self) -> httpx.QueryParams:
        return self.requests[-1].url.params
