import httpx
import pytest
from django.core.cache import cache

from tools import stub_providers
from trips.providers.open_meteo import OpenMeteoClient
from trips.providers.tomtom import TomTomClient
from trips.services import clients


class ProviderStub:
    """Answers provider requests offline. Set `override` to change some of the answers."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.override = None

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.override and (response := self.override(request)):
            return response
        status, body = stub_providers.respond(str(request.url))
        return httpx.Response(status, json=body)

    def count(self, fragment: str) -> int:
        return sum(fragment in str(request.url) for request in self.requests)


@pytest.fixture(autouse=True)
def empty_cache():
    cache.clear()


@pytest.fixture
def providers(monkeypatch) -> ProviderStub:
    stub = ProviderStub()
    client = httpx.Client(transport=httpx.MockTransport(stub.handle))
    tomtom = TomTomClient("secret-key", "https://tomtom.test", client)
    open_meteo = OpenMeteoClient("https://meteo.test", client)
    monkeypatch.setattr(clients, "routing_client", lambda: tomtom)
    monkeypatch.setattr(clients, "weather_client", lambda: open_meteo)
    return stub
