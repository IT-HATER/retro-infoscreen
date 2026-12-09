import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


class FakeResponse:
    def __init__(self, payload, status=200):
        self._payload, self.status_code = payload, status

    def json(self):
        return self._payload

    @property
    def text(self):
        return self._payload if isinstance(self._payload, str) else ""

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


class FakeCookies(dict):
    def set(self, key, value):
        self[key] = value


class FakeSession:
    """Returns queued payloads per URL substring and records every call."""

    def __init__(self, routes):
        self.routes, self.calls, self.headers, self.cookies = routes, [], {}, FakeCookies()

    def _answer(self, method, url, **kw):
        self.calls.append((method, url, kw))
        for key, value in self.routes.items():
            if key in url:
                payload = value(kw) if callable(value) else value
                return payload if isinstance(payload, FakeResponse) else FakeResponse(payload)
        raise AssertionError(f"unexpected request {url}")

    def get(self, url, **kw):
        return self._answer("GET", url, **kw)

    def post(self, url, **kw):
        return self._answer("POST", url, **kw)


@pytest.fixture
def fake_session():
    return FakeSession
