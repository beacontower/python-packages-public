"""Status-handling regression tests for :class:`BeaconTowerClient`.

A data endpoint that returns an error status -- e.g. a 403 ``{"error": "forbidden"}``
from a missing privilege -- must raise, not have its error body silently parsed into an
empty result. That silent coercion is what made a permission failure look like
"0 devices" and let the KPI pipeline ship a zeroed report as if it were healthy.
"""

import httpx
import pytest

from beacontower.metadata.client import BeaconTowerClient, _identify_gateway


def _client() -> BeaconTowerClient:
    client = BeaconTowerClient("http://gateway/api/v1/", "user", "pw", resolve_url=False)
    client.header = {"Authorization": "Bearer test"}  # pre-set so no auth round-trip is attempted
    return client


def _response(status: int, body: object) -> httpx.Response:
    return httpx.Response(status, json=body, request=httpx.Request("GET", "http://gateway/"))


def test_paginated_endpoint_raises_on_forbidden(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(httpx, "get", lambda *a, **k: _response(403, {"error": "forbidden", "message": "Not permitted"}))
    with pytest.raises(httpx.HTTPStatusError):
        _client().get_devices()


def test_list_endpoint_raises_on_forbidden(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(httpx, "get", lambda *a, **k: _response(403, {"error": "forbidden"}))
    with pytest.raises(httpx.HTTPStatusError):
        _client().get_organizations()


def test_server_error_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(httpx, "get", lambda *a, **k: _response(500, {"error": "boom"}))
    with pytest.raises(httpx.HTTPStatusError):
        _client().get_assets()


def test_genuine_empty_does_not_raise(monkeypatch: pytest.MonkeyPatch) -> None:
    # A real 200 with no items is legitimate (an org with no devices) and must NOT raise.
    monkeypatch.setattr(httpx, "get", lambda *a, **k: _response(200, {"items": [], "continuationToken": None}))
    assert list(_client().get_devices()) == []


def test_an_expired_token_is_fetched_again_once(monkeypatch: pytest.MonkeyPatch) -> None:
    client = BeaconTowerClient("http://gateway/api/v1/", "user", "pw", resolve_url=False)
    logins: list[int] = []
    answers = [_response(401, {}), _response(200, [])]

    def login(*a: object, **k: object) -> httpx.Response:
        logins.append(1)
        return _response(200, {"accessToken": f"t{len(logins)}"})

    monkeypatch.setattr(httpx, "post", login)
    monkeypatch.setattr(httpx, "get", lambda *a, **k: answers.pop(0))
    assert client.get_organizations() == []
    assert len(logins) == 2
    assert client.header == {"Authorization": "Bearer t2"}


def test_a_header_set_by_hand_is_not_replaced(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(httpx, "get", lambda *a, **k: _response(401, {}))
    with pytest.raises(httpx.HTTPStatusError):
        _client().get_organizations()


_ENV_CONFIG = "window.envConfig = {\n  coreApi: {\n    url: 'https://tower.example/api/v1'\n  }\n};"


def _frontend(monkeypatch: pytest.MonkeyPatch, pages: dict[str, str]) -> None:
    """Serve `pages` (path -> body) to the httpx.Client that URL resolution opens; any other path is a 404."""

    def handler(request: httpx.Request) -> httpx.Response:
        body = pages.get(request.url.path)
        return httpx.Response(404) if body is None else httpx.Response(200, text=body)

    real_client = httpx.Client
    monkeypatch.setattr(httpx, "Client", lambda **kwargs: real_client(base_url=kwargs["base_url"], transport=httpx.MockTransport(handler)))


def test_bare_host_resolves_through_a_versioned_script(monkeypatch: pytest.MonkeyPatch) -> None:
    _frontend(monkeypatch, {"/": '<script src="/version.0.20.7.js"></script>', "/envConfig.0.20.7.js": _ENV_CONFIG})
    assert _identify_gateway("tower.example") == "https://tower.example/api/v1/"


def test_bare_host_resolves_through_version_js(monkeypatch: pytest.MonkeyPatch) -> None:
    version = "0.30.0-prod.33@sha256:1cbe"
    _frontend(
        monkeypatch,
        {
            "/": '<!-- <script src="/envConfig.js"></script> -->\n<script type="module" src="/version.js"></script>',
            "/version.js": f"window.clientVersion = '{version}';\nwindow.appVersion = 'unknown';",
            f"/envConfig.{version}.js": _ENV_CONFIG,
        },
    )
    assert _identify_gateway("https://tower.example/") == "https://tower.example/api/v1/"


def test_a_page_that_is_no_frontend_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    _frontend(monkeypatch, {"/": "<html>hello</html>"})
    with pytest.raises(RuntimeError, match="not a Beacon Tower frontend"):
        _identify_gateway("tower.example")


@pytest.mark.parametrize(
    ("given", "resolved"),
    [
        ("https://tower.example/api", "https://tower.example/api/v1/"),
        ("https://tower.example/api/", "https://tower.example/api/v1/"),
        ("https://tower.example/api/v1", "https://tower.example/api/v1/"),
        ("https://tower.example/gateway/api", "https://tower.example/gateway/api/"),
    ],
)
def test_an_api_address_is_not_looked_up(given: str, resolved: str) -> None:
    assert _identify_gateway(given) == resolved


def test_verify_reaches_every_request(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[object] = []

    def post(*_: object, **kwargs: object) -> httpx.Response:
        seen.append(kwargs["verify"])
        return _response(200, {"accessToken": "t"})

    def get(*_: object, **kwargs: object) -> httpx.Response:
        seen.append(kwargs["verify"])
        return _response(200, {"items": [], "continuationToken": None})

    monkeypatch.setattr(httpx, "post", post)
    monkeypatch.setattr(httpx, "get", get)
    BeaconTowerClient("http://gateway/api/v1/", "user", "pw", resolve_url=False, verify=False).check_auth()
    assert seen == [False, False]


_ASSETS = [
    {"id": "pump-1", "modelId": "dtmi:example:pump;1", "displayName": "Pump 1", "tags": ["site:north", "Line:A"]},
    {"id": "pump-2", "modelId": "dtmi:example:pump;1", "displayName": "Pump 2", "tags": ["site:south", "line:A"]},
    {"id": "valve-1", "modelId": "dtmi:example:valve;1", "displayName": "Valve 1", "tags": None},
    {"id": "valve-2", "modelId": "dtmi:example:valve;1", "displayName": "Valve 2"},
]


def test_assets_carry_their_tags(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(httpx, "get", lambda *a, **k: _response(200, _ASSETS))
    pump, _, valve, other = _client().get_assets()
    assert pump.tags == ["site:north", "Line:A"]
    assert valve.tags == [] and other.tags == []


def test_tags_give_no_values() -> None:
    from beacontower.metadata.datamodel import Asset

    assert not hasattr(Asset, "tag")


def test_assets_are_selected_by_model_on_any_version(monkeypatch: pytest.MonkeyPatch) -> None:
    assets = [
        {"id": "loc-12", "modelId": "dtmi:example:location;1.2", "displayName": "A"},
        {"id": "loc-13", "modelId": "dtmi:example:location;1.3", "displayName": "B"},
        {"id": "pump-1", "modelId": "dtmi:example:pump;1", "displayName": "C"},
    ]
    monkeypatch.setattr(httpx, "get", lambda *a, **k: _response(200, assets))
    client = _client()
    assert [asset.id for asset in client.get_assets(model="dtmi:example:location")] == ["loc-12", "loc-13"]
    assert [asset.id for asset in client.get_assets(model="dtmi:example:location;1.3")] == ["loc-13"]
    assert client.get_assets(model="dtmi:example:loc") == []
    assert client.get_assets()[0].model_name == "dtmi:example:location"


@pytest.mark.parametrize(("read", "kind"), [("get_reported_properties", "reported"), ("get_desired_properties", "desired")])
def test_properties_are_read_from_the_asset(monkeypatch: pytest.MonkeyPatch, read: str, kind: str) -> None:
    seen: list[str] = []
    held = {"priceArea": "SE4", "plan": {"steps": [{"at": "06:00", "kw": 3.7}]}, "enabled": True}

    def get(url: str, **kwargs: object) -> httpx.Response:
        seen.append(url)
        return _response(200, held)

    monkeypatch.setattr(httpx, "get", get)
    assert getattr(_client(), read)("site-1") == held
    assert seen[-1].endswith(f"assets/site-1/properties/{kind}")


def test_an_asset_without_properties_reads_as_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(httpx, "get", lambda *a, **k: _response(200, {}))
    assert _client().get_reported_properties("site-1") == {}
    assert _client().get_desired_properties("site-1") == {}


def test_assets_are_selected_by_tag(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(httpx, "get", lambda *a, **k: _response(200, _ASSETS))
    client = _client()
    assert [asset.id for asset in client.get_assets(tags=["site:north"])] == ["pump-1"]
    assert [asset.id for asset in client.get_assets(tags="site:south")] == ["pump-2"]
    assert [asset.id for asset in client.get_assets(tags=["site:south", "line:A"])] == ["pump-2"]
    assert client.get_assets(tags=["site:north", "line:A"]) == []
    assert len(client.get_assets(tags=[])) == 4


def test_tags_select_within_an_organization(monkeypatch: pytest.MonkeyPatch) -> None:
    from beacontower.metadata.datamodel import Relation

    monkeypatch.setattr(httpx, "get", lambda *a, **k: _response(200, _ASSETS))
    owned = [
        Relation(subjectType="organization", subjectId="org", relation="owner", resourceType="asset", resourceId=asset_id)
        for asset_id in ("pump-2", "valve-1")
    ]
    assert [asset.id for asset in _client().get_assets(owned)] == ["pump-2", "valve-1"]
    assert [asset.id for asset in _client().get_assets(owned, tags=["line:A"])] == ["pump-2"]


def _puts(monkeypatch: pytest.MonkeyPatch, status: int = 204) -> list[tuple[str, dict]]:
    """Answer every PUT with `status`, and return the list the calls are recorded in."""
    seen: list[tuple[str, dict]] = []

    def put(url: str, **kwargs: object) -> httpx.Response:
        seen.append((url, kwargs))
        return httpx.Response(status, request=httpx.Request("PUT", url))

    monkeypatch.setattr(httpx, "put", put)
    return seen


def test_desired_properties_are_put_on_the_asset(monkeypatch: pytest.MonkeyPatch) -> None:
    seen = _puts(monkeypatch)
    properties = {"setpoint": 21.5, "mode": "auto", "enabled": True, "schedule": {"start": "06:00", "days": ["mon", "tue"]}}
    assert _client().set_desired_properties("pump-1", properties) is None
    ((url, sent),) = seen
    assert url == "http://gateway/api/v1/assets/pump-1/properties/desired"
    assert sent["json"] == properties
    assert sent["headers"] == {"Authorization": "Bearer test"}
    assert sent["timeout"] == 60.0


def test_a_desired_write_takes_the_longer_of_its_timeout_and_the_clients(monkeypatch: pytest.MonkeyPatch) -> None:
    seen = _puts(monkeypatch)
    for timeout in (5.0, 120.0):
        client = BeaconTowerClient("http://gateway/api/v1/", "user", "pw", resolve_url=False, timeout=timeout)
        client.header = {"Authorization": "Bearer test"}
        client.set_desired_properties("pump-1", {"setpoint": 1})
    _client().set_desired_properties("pump-1", {"setpoint": 1}, timeout=300)
    assert [sent["timeout"] for _, sent in seen] == [60.0, 120.0, 300]


def test_a_call_without_a_timeout_of_its_own_keeps_the_clients(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[object] = []

    def get(*_: object, **kwargs: object) -> httpx.Response:
        seen.append(kwargs.get("timeout"))
        return _response(200, [])

    monkeypatch.setattr(httpx, "get", get)
    client = BeaconTowerClient("http://gateway/api/v1/", "user", "pw", resolve_url=False, timeout=7.0)
    client.header = {"Authorization": "Bearer test"}
    client.get_assets()
    _client().get_assets()
    assert seen == [7.0, None]


def test_a_refused_desired_write_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    _puts(monkeypatch, status=404)
    with pytest.raises(httpx.HTTPStatusError):
        _client().set_desired_properties("unknown", {"setpoint": 1})


def test_a_desired_write_names_at_least_one_property(monkeypatch: pytest.MonkeyPatch) -> None:
    seen = _puts(monkeypatch)
    with pytest.raises(ValueError, match="at least one property"):
        _client().set_desired_properties("pump-1", {})
    assert seen == []
