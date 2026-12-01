"""The API reader's reads of values of any kind: the newest per asset and name, and the rows of a period."""

from datetime import UTC, datetime, timedelta

import httpx
import pandas as pd
import pytest
from beacontower.timeseries import TelemetryClient
from beacontower.timeseries.datamodel import TimeseriesCredentials

COLUMNS = ["asset_id", "timeseries_name", "type", "time", "value"]


def _t(hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 11, 16, hour, minute, tzinfo=UTC)


class _Api:
    """Stands in for BeaconTowerClient: records the paths and bodies posted and plays back answers."""

    def __init__(self, *answers: dict) -> None:
        self.answers = list(answers)
        self.posts: list[tuple[str, dict]] = []
        self.header = {"Authorization": "Bearer t"}

    def _post_json(self, path: str, *, json: dict) -> dict:
        self.posts.append((path, {**json, **({"read": dict(json["read"])} if "read" in json else {})}))
        return self.answers.pop(0)


def _client(*answers: dict, **options) -> tuple[TelemetryClient, _Api]:
    api = _Api(*answers)
    return TelemetryClient.from_beacon_tower_client(api, **options), api


def _last(asset: str, name: str, value: object, time: str, type_: str = "propertyReported", component: str | None = None) -> dict:
    return {"timestamp": time, "assetId": asset, "componentId": component, "timeseriesName": name, "timeseriesType": type_, "value": value}


def _series(asset: str, name: str, items: list[tuple[str, object]], type_: str = "telemetry") -> dict:
    return {"assetId": asset, "name": name, "type": type_, "componentId": None, "items": [{"timestamp": t, "value": v} for t, v in items]}


def test_latest_values_of_every_kind_for_several_assets_in_one_request() -> None:
    client, api = _client(
        {
            "items": [
                _last("pump-1", "mode", "auto", "2024-03-01T08:00:00Z"),
                _last("pump-1", "enabled", False, "2026-11-16T09:00:00Z"),
                _last("pump-1", "power", 12.5, "2026-11-16T09:59:00Z", "telemetry"),
                _last("pump-1", "schedule", '{"start": "06:00", "days": ["mon", "tue"]}', "2026-11-01T00:00:00Z"),
                _last("pump-2", "mode", "manual", "2026-11-16T07:00:00Z"),
                _last("pump-2", "limits", "[1, 2.5]", "2026-11-16T07:00:00Z"),
            ]
        }
    )
    out = client.get_latest_values(["pump-1", "pump-2"], ["mode", "enabled", "power", "schedule", "limits"])
    ((path, body),) = api.posts
    assert path == "timeseries/get/last"
    assert [item["assetId"] for item in body["items"]] == ["pump-1", "pump-2"]
    assert body["items"][0]["timeseries"][:3] == [
        {"name": "mode", "type": "telemetry"},
        {"name": "mode", "type": "propertyReported"},
        {"name": "enabled", "type": "telemetry"},
    ]
    assert len(body["items"][1]["timeseries"]) == 10
    assert list(out.columns) == COLUMNS
    assert list(zip(out["asset_id"], out["timeseries_name"], strict=True)) == [
        ("pump-1", "mode"),
        ("pump-1", "enabled"),
        ("pump-1", "power"),
        ("pump-1", "schedule"),
        ("pump-2", "mode"),
        ("pump-2", "limits"),
    ]
    assert out["value"].tolist() == ["auto", False, 12.5, {"start": "06:00", "days": ["mon", "tue"]}, "manual", [1, 2.5]]
    assert out["type"].tolist() == [
        "propertyReported",
        "propertyReported",
        "telemetry",
        "propertyReported",
        "propertyReported",
        "propertyReported",
    ]
    assert out["time"].iloc[0] == pd.Timestamp("2024-03-01T08:00:00Z")
    assert str(out["time"].dtype).startswith("datetime64") and str(out["time"].dt.tz) == "UTC"


def test_latest_value_is_the_newest_among_the_types() -> None:
    client, _ = _client(
        {
            "items": [
                _last("a", "level", 1, "2026-11-16T08:00:00Z", "telemetry"),
                _last("a", "level", 2, "2026-11-16T09:00:00Z", "propertyReported"),
            ]
        }
    )
    out = client.get_latest_values("a", "level")
    assert out["value"].tolist() == [2]
    assert out["type"].tolist() == ["propertyReported"]


def test_latest_values_take_one_name_one_type_and_text_that_is_no_json() -> None:
    client, api = _client(
        {"items": [_last("a", "note", "{not json", "2026-11-16T08:00:00"), _last("a", "note", None, "2026-11-16T09:00:00Z")]}
    )
    out = client.get_latest_values("a", "note", types="propertyReported")
    assert api.posts[0][1] == {"items": [{"assetId": "a", "timeseries": [{"name": "note", "type": "propertyReported"}]}]}
    assert out["value"].tolist() == ["{not json"]
    assert out["time"].tolist() == [pd.Timestamp(_t(8))]


def test_latest_values_keep_to_the_clients_component() -> None:
    rows = {
        "items": [_last("a", "mode", "root", "2026-11-16T09:00:00Z"), _last("a", "mode", "pump", "2026-11-16T08:00:00Z", component="pump")]
    }
    root, _ = _client(rows)
    assert root.get_latest_values("a", "mode")["value"].tolist() == ["root"]
    pump, _ = _client(rows, component_id="pump")
    assert pump.get_latest_values("a", "mode")["value"].tolist() == ["pump"]


def test_latest_values_of_many_assets_are_read_fifty_at_a_time() -> None:
    assets = [f"asset-{i}" for i in range(120)]
    client, api = _client({"items": [_last("asset-0", "mode", "a", "2026-11-16T09:00:00Z")]}, {"items": []}, {"items": None})
    out = client.get_latest_values(assets, ["mode"])
    assert [len(body["items"]) for _, body in api.posts] == [50, 50, 20]
    assert out["asset_id"].tolist() == ["asset-0"]


def test_latest_values_without_readings_or_names_is_an_empty_frame() -> None:
    client, api = _client({"items": []})
    out = client.get_latest_values(["a"], ["mode"])
    assert out.empty and list(out.columns) == COLUMNS
    assert client.get_latest_values([], ["mode"]).empty
    assert client.get_latest_values(["a"], []).empty
    assert len(api.posts) == 1


def test_latest_values_names_its_types() -> None:
    client, api = _client()
    with pytest.raises(ValueError, match="read propertyDesired with get_rows"):
        client.get_latest_values("a", "setpoint", types=["propertyReported", "propertyDesired"])
    assert api.posts == []


def test_rows_of_several_assets_and_names_in_one_query() -> None:
    client, api = _client(
        {
            "rows": [
                _series("pump-1", "power", [("2026-11-16T10:05:00Z", 1.5), ("2026-11-16T10:20:00Z", 2)]),
                _series("pump-2", "power", [("2026-11-16T10:10:00Z", 7.0)]),
                _series("pump-2", "state", [("2026-11-16T10:00:00Z", "running"), ("2026-11-16T10:15:00Z", True)]),
            ]
        }
    )
    out = client.get_rows(["pump-1", "pump-2"], ["power", "state"], _t(10), _t(11))
    ((path, body),) = api.posts
    assert path == "timeseries/query"
    assert body == {
        "select": "rows",
        "assetScope": ["pump-1", "pump-2"],
        "read": {
            "signals": ["power", "state"],
            "types": ["telemetry"],
            "from": "2026-11-16T10:00:00+00:00",
            "to": "2026-11-16T11:00:00+00:00",
        },
        "pageSize": 10_000,
    }
    assert list(out.columns) == COLUMNS
    assert out["time"].tolist() == [pd.Timestamp(_t(10, m)) for m in (0, 5, 10, 15, 20)]
    assert out["asset_id"].tolist() == ["pump-2", "pump-1", "pump-2", "pump-2", "pump-1"]
    assert out["value"].tolist() == ["running", 1.5, 7.0, True, 2]
    assert set(out["type"]) == {"telemetry"}


def test_rows_of_desired_properties_decode_objects() -> None:
    client, api = _client(
        {
            "rows": [
                _series("pump-1", "schedule", [("2026-11-16T10:00:00Z", '{"start": "06:00"}')], "propertyDesired"),
                _series("pump-1", "setpoint", [("2026-11-16T10:30:00Z", 21.5)], "propertyDesired"),
            ]
        }
    )
    out = client.get_rows("pump-1", ["schedule", "setpoint"], _t(10), _t(11), types="propertyDesired")
    assert api.posts[0][1]["assetScope"] == ["pump-1"]
    assert api.posts[0][1]["read"]["types"] == ["propertyDesired"]
    assert out["value"].tolist() == [{"start": "06:00"}, 21.5]
    assert out["type"].tolist() == ["propertyDesired", "propertyDesired"]


def test_rows_follow_pages() -> None:
    first = {"rows": [_series("a", "power", [("2026-11-16T10:00:00Z", 1.0)])], "continuationToken": "next"}
    second = {"rows": [_series("a", "power", [("2026-11-16T10:30:00Z", 2.0)])], "continuationToken": None}
    client, api = _client(first, second)
    out = client.get_rows("a", "power", _t(10), _t(11))
    assert out["value"].tolist() == [1.0, 2.0]
    assert "continuationToken" not in api.posts[0][1]
    assert api.posts[1][1]["continuationToken"] == "next"


def test_rows_of_a_long_period_are_read_in_consecutive_parts() -> None:
    start, end = datetime(2024, 1, 1, tzinfo=UTC), datetime(2026, 6, 1, tzinfo=UTC)
    client, api = _client(
        {"rows": [_series("a", "mode", [("2024-06-01T00:00:00Z", "auto")], "propertyReported")]},
        {"rows": []},
        {"rows": [_series("a", "mode", [("2026-05-01T00:00:00Z", "manual")], "propertyReported")]},
    )
    out = client.get_rows("a", "mode", start, end, types=["propertyReported"])
    windows = [(pd.Timestamp(body["read"]["from"]), pd.Timestamp(body["read"]["to"])) for _, body in api.posts]
    assert len(windows) == 3
    assert windows[0][0] == pd.Timestamp(start) and windows[-1][1] == pd.Timestamp(end)
    assert all(earlier[1] == later[0] for earlier, later in zip(windows, windows[1:], strict=False))
    assert all(to - from_ <= timedelta(days=366) for from_, to in windows)
    assert out["value"].tolist() == ["auto", "manual"]


def test_rows_end_now_by_default_and_take_times_without_a_zone_as_utc() -> None:
    client, api = _client({"rows": []}, {"rows": []})
    before = datetime.now(UTC)
    out = client.get_rows("a", "power", before - timedelta(hours=1))
    assert before <= pd.Timestamp(api.posts[0][1]["read"]["to"]) <= datetime.now(UTC)
    assert out.empty and list(out.columns) == COLUMNS
    client.get_rows("a", "power", datetime(2026, 11, 16, 10), datetime(2026, 11, 16, 11))
    assert api.posts[1][1]["read"]["from"] == "2026-11-16T10:00:00+00:00"


def test_rows_keep_to_the_clients_component_and_many_assets_go_fifty_at_a_time() -> None:
    client, api = _client({"rows": []}, {"rows": []}, component_id="pump")
    client.get_rows([f"asset-{i}" for i in range(60)], "power", _t(10), _t(11))
    assert [len(body["assetScope"]) for _, body in api.posts] == [50, 10]
    assert api.posts[0][1]["read"]["componentId"] == "pump"


def test_rows_of_a_period_that_runs_backwards_or_is_empty() -> None:
    client, api = _client()
    with pytest.raises(ValueError, match="is before dt_start"):
        client.get_rows("a", "power", _t(11), _t(10))
    assert client.get_rows("a", "power", _t(10), _t(10)).empty
    assert client.get_rows([], "power", _t(10), _t(11)).empty
    assert api.posts == []


def test_a_refused_read_says_why() -> None:
    client, api = _client()

    def refuse(path: str, *, json: dict) -> dict:
        request = httpx.Request("POST", f"http://gateway/{path}")
        response = httpx.Response(400, json={"status": 400, "detail": "read.types holds an unknown type"}, request=request)
        raise httpx.HTTPStatusError("bad", request=request, response=response)

    api._post_json = refuse
    with pytest.raises(RuntimeError, match=r"refused the read of timeseries/query \(400\): read.types holds an unknown type"):
        client.get_rows("a", "power", _t(10), _t(11), types=["other"])
    with pytest.raises(RuntimeError, match=r"refused the read of timeseries/get/last \(400\)"):
        client.get_latest_values("a", "power")


def test_these_reads_go_through_the_api() -> None:
    database = TelemetryClient.from_postgres(TimeseriesCredentials(host="h", login="l", password="p"))
    with pytest.raises(NotImplementedError, match="get_rows reads through the timeseries API"):
        database.get_rows("a", "power", _t(10), _t(11))
    with pytest.raises(NotImplementedError, match="get_latest_values reads through the timeseries API"):
        database.get_latest_values("a", "power")
