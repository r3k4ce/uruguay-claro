"""Strictly typed wrapper over FastAPI's TestClient for pytest suites."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Protocol, cast

from fastapi import FastAPI
from fastapi.testclient import TestClient


class ApiResponse(Protocol):
    """Subset of Starlette TestClient response used in tests."""

    status_code: int
    text: str
    headers: Mapping[str, str]

    def json(self) -> object: ...


class _RawTestClient(Protocol):
    def get(self, url: str) -> ApiResponse: ...

    def post(
        self,
        url: str,
        *,
        json: dict[str, object] | None = None,
        headers: dict[str, str] | None = None,
    ) -> ApiResponse: ...


class ApiClient:
    """Thin typed facade over ``fastapi.testclient.TestClient``."""

    def __init__(self, app: FastAPI) -> None:
        self._client: _RawTestClient = cast("_RawTestClient", TestClient(app))

    def get(self, url: str) -> ApiResponse:
        """Send an HTTP GET request to ``url``."""
        return self._client.get(url)

    def post(
        self,
        url: str,
        *,
        json: dict[str, object] | None = None,
        headers: dict[str, str] | None = None,
    ) -> ApiResponse:
        """Send an HTTP POST request with optional JSON payload and headers."""
        return self._client.post(url, json=json, headers=headers)
