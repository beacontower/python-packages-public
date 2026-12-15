# beacontower

[![PyPI](https://img.shields.io/pypi/v/beacontower)](https://pypi.org/project/beacontower/)
[![Python](https://img.shields.io/pypi/pyversions/beacontower)](https://pypi.org/project/beacontower/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](https://github.com/beacontower/python-packages-public/blob/main/beacontower/LICENSE)
[![Publish](https://github.com/beacontower/python-packages-public/actions/workflows/publish.yml/badge.svg?branch=main)](https://github.com/beacontower/python-packages-public/actions/workflows/publish.yml)
[![Coverage](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/beacontower/python-packages-public/badges/coverage.json)](https://github.com/beacontower/python-packages-public/actions/workflows/publish.yml)
[![mypy: strict](https://img.shields.io/badge/mypy-strict-blue)](https://mypy.readthedocs.io/en/stable/command_line.html#cmdoption-mypy-strict)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)

Python client for [Beacon Tower](https://github.com/beacontower): the assets, models,
devices and organizations of a tenant, the timeseries its assets report, and the data
provider's sources and their instances.

```
pip install beacontower
```

Python 3.11 to 3.14. Reading timeseries straight from the database also needs
`pip install "beacontower[postgres]"`.

## What it is for

The package is for code that works with a Beacon Tower tenant's data from Python: ML
pipelines and data science first, and scripts and integrations next. It answers in pydantic
models and pandas DataFrames, so the data goes straight into analysis.

- **Metadata:** the organizations, assets (with their tags), models (their DTDL: signals,
  units, types), devices, enrollment groups, providers and the asset graph that the login
  may see.
- **Timeseries:** what assets report, read through the timeseries API or straight from
  TimescaleDB. It gives averages and time-weighted averages per bin, the value as of
  fixed times, raw readings, the latest value, and every reading of an asset. For several
  assets at once it gives the newest value and the readings of a period, of any kind:
  numbers, strings, booleans and objects.
- **Desired properties:** writing the values wanted of an asset's properties, which Beacon
  Tower routes to the asset's provider.
- **API providers:** the sources the API provider polls (weather, electricity prices,
  exchange rates). It shows their state, and makes and removes their instances.

It reads, and it writes two things: the desired properties of an asset, and API provider
instances, which it makes and removes. It doesn't
cover the rest of the platform: registering or onboarding devices, writing telemetry,
users and permissions, dashboards, alarms or live streams. It has no async client.

## Logging in

`BeaconTowerClient(url, user_name, password)` logs in with a user name and password, through
the API's password login (`/auth/ropc`), and logs in again when its token runs out. **The
account must not use MFA.** The password login has no field for a one-time code, so an
account with an authenticator set up can't log in through it. Use an account that is
exempt from MFA, such as the integration or ML user a tenant's administrator sets up with
the `mfa-exempt` role, and keep its password in a secret store, not in code.

The `url` is the address you open Beacon Tower at in a browser, and the client finds the API
from it. Every call answers with what that account may see.

## Examples

[`examples/`](https://github.com/beacontower/python-packages-public/tree/main/beacontower/examples) has a short script for every operation. Each one finds its own
data from what the login can see, so you set the address and the account and run any of
them:

```
export BEACONTOWER_URL=https://<your-beacon-tower> BEACONTOWER_USER=... BEACONTOWER_PASSWORD=...
python examples/login.py
```

| Script | Shows |
|---|---|
| `login.py` | logging in, and where the API is |
| `organizations.py` | organizations, and the assets and models in each |
| `assets_and_models.py` | assets, a model, and the signals and properties it defines |
| `assets_by_tag.py` | the tags assets carry, and the assets with a given tag |
| `devices.py` | devices, enrollment groups and a group's devices |
| `providers.py` | the providers that bring data in |
| `graph.py` | the asset graph |
| `latest_values.py` | the newest reading of every signal of an asset |
| `averages.py` | hourly averages over a day |
| `time_weighted_average.py` | time-weighted averages |
| `values_at_times.py` | the value at fixed times |
| `raw_values.py` | every reading of a signal in a period |
| `dump_values.py` | every reading of an asset, all signals |
| `latest_of_any_type.py` | the newest value of every signal and property of several assets: numbers, strings, booleans, objects |
| `rows.py` | the readings of a signal for several assets at once, and the property values an asset reported |
| `set_desired_property.py` | setting the desired value of a property and reading it back (writes; asks for `--yes`) |
| `from_postgres.py` | the same reads straight from TimescaleDB |
| `api_provider_status.py` | which API provider sources are on, and their instances |
| `api_provider_instance.py` | making, reading and removing instances for Malmö's weather and SE4 prices (writes; asks for `--yes`) |

## Metadata

```python
from beacontower.metadata import BeaconTowerClient

bt = BeaconTowerClient("https://<your-beacon-tower>", "<user name>", "<password>")
bt.check_auth()

assets = bt.get_assets()
model = bt.get_dtdl_model(assets[0].model_id)
```

The address is the one you open Beacon Tower at in a browser; the client finds the API
from it. The API's own address (`https://<host>/api/v1`) works as well; pass `resolve_url=False`
to have any address used exactly as given. For a deployment signed by its own
certificate authority, pass `verify="<path to its CA bundle>"`.

### Tags and models

Tags are for selecting assets. Each asset carries its tags as `"key:value"` strings, and
`get_assets(tags=[...])` selects the assets that carry every tag given. `model=` selects
the assets of one model, on any version of it when the id is given without one:

```python
north = bt.get_assets(tags=["site:north"])
pumps = bt.get_assets(model="dtmi:example:pump")  # ;1.2 and ;1.3 alike
```

Both go together with the organization scope: `bt.get_assets(relations, tags=["site:north"])`.
What an asset holds is not in its tags but in its properties, next.

### Properties

`get_reported_properties` gives the values an asset's properties have now, by name, and
`get_desired_properties` the values last asked of them. A value comes back as it is held,
an object or a list included:

```python
bt.get_reported_properties("site-1")  # {'priceArea': 'SE4', 'timezone': 'Europe/Stockholm'}
bt.get_desired_properties("site-1")
```

`set_desired_properties` writes the values wanted of an asset's properties: numbers,
strings, booleans, or objects and lists, as the asset's model defines each.

```python
bt.set_desired_properties("pump-1", {"setpoint": 21.5, "mode": "auto"})
```

Beacon Tower routes the values to the asset's provider and answers once the provider has
taken them, so a call that returns has been delivered. The call has 60 seconds for that,
or the client's own `timeout` when that is longer; `timeout=` on the call sets another.
What was asked is read back with `get_desired_properties`; how a property's desired and
reported values changed over time is in the timeseries, as `get_rows(..., types=["propertyDesired"])`, below.

## Timeseries

A `TelemetryClient` is created in one of two ways and used the same way afterwards.

```python
from datetime import UTC, datetime, timedelta
from beacontower.timeseries import TelemetryClient

# Through the timeseries API: the same address and login as above.
telemetry = TelemetryClient.from_api("https://<your-beacon-tower>", "<user name>", "<password>")

# Or straight from the TimescaleDB, for those with access to it
# (pip install "beacontower[postgres]").
telemetry = TelemetryClient.from_postgres(host="...", login="...", password="...")

hourly = telemetry.get_values_range(
    model_id=asset.model_id,
    asset_id=asset.id,
    timeseries_name="temperature",
    dt_start=datetime(2026, 11, 2, tzinfo=UTC),
    dt_end=datetime(2026, 11, 9, tzinfo=UTC),
    bin_size=timedelta(hours=1),
    do_average=True,
)
```

| Method | Answers |
|---|---|
| `get_latest_value` | the newest reading at or before a time |
| `get_values_range` | per bin: the average (`do_average`), the time-weighted average (`do_twa`), or by default the reading as of each bin label; `raw_values` gives the readings themselves |
| `get_time_weighted_average` | per bin, each reading weighed by how long it stood |
| `dump_values` | every reading of an asset in a period |
| `get_latest_values` | the newest value of each signal or property of several assets, of any kind and any age |
| `get_rows` | every reading of the signals or properties of several assets in a period, of any kind |
| `check_connection` | raises unless the source is reachable with the credentials |

An existing `BeaconTowerClient` can be reused: `TelemetryClient.from_beacon_tower_client(bt)`.

The value a read falls back to (`default_if_none_value`, `default_value_if_none`) must be a finite
number, an int or a float. NaN, infinity or anything else raises `ValueError` or `TypeError` before
anything is read. Count empty bins with `cnt`, which `return_count=True` gives.

### Values of any kind, for several assets

`get_latest_values` and `get_rows` take several assets and several names in one call and
answer values as they are stored: numbers, strings and booleans, and objects and lists as
dicts and lists. Both answer a long DataFrame with the columns `asset_id`,
`timeseries_name`, `type`, `time` (UTC) and `value`, and both read through the timeseries
API (`TelemetryClient.from_api` or `from_beacon_tower_client`).

```python
pumps = [asset.id for asset in bt.get_assets(tags=["site:north"])]

# The newest value of each, whatever its age: one row per asset and name.
latest = telemetry.get_latest_values(pumps, ["mode", "setpoint", "schedule"])

# Every reading of a period, oldest first.
power = telemetry.get_rows(pumps, ["power"], datetime(2026, 11, 2, tzinfo=UTC), datetime(2026, 11, 9, tzinfo=UTC))
asked = telemetry.get_rows("pump-1", "setpoint", datetime(2026, 1, 1, tzinfo=UTC), types=["propertyDesired"])
```

`types` names the timeseries types read. `get_latest_values` looks in `telemetry` and
`propertyReported` (what an asset reports of a property) and returns the newest reading
among them. `get_rows` reads `telemetry` by default, and `propertyReported` or
`propertyDesired` (what was asked of the asset) when named. Its period ends now when
`dt_end` is omitted and may be of any length: the API takes up to 366 days in one query, and
`get_rows` reads a longer period in consecutive parts.

### Where the two sources differ

The methods, arguments and shapes are the same, and for one component of numeric
telemetry the two give the same frames. They were compared read by read against
timeseries API 0.2.15. The answers differ in these cases:

| | Timeseries API | Database |
|---|---|---|
| Time-weighted average after now | No value: a bin that starts after the current time gets `default_if_none_value`, also when it holds future-dated readings | The last reading is held, and future-dated readings are weighed |
| Time-weighted average, start of the bins | `dt_start` must lie on the API's grid (whole multiples of the bin size from a Monday at midnight UTC), else `ValueError` | Counted from any `dt_start` |
| Time-weighted average, `how` | `"locf"` only | `"locf"` and `"linear"`; needs the `timescaledb_toolkit` extension |
| Component | One, the root unless `component_id` is given | Every component together |
| Types | `telemetry` unless `types` is given | Every type together |
| `dump_values` `type` column | The timeseries type, such as `telemetry` | The value's kind, such as `doublevalue` |

Both skip readings that hold no number (NaN, or a non-numeric value), read the period as
`[dt_start, dt_end)`, weigh a last bin that runs past `dt_end` to its own end, and label
bins in UTC. The averages and the value-at-time read are cut on the same fixed grid by
both.

### Gateways without `timeseries/query`

Gateways released before the timeseries API's `timeseries/query` was routed answer it
404. The client then reads through `timeseries/get` and `timeseries/get/last` instead,
until `do_reset`, and bins the readings itself as the API bins them.

This fallback is temporary: it will be removed from a later version of this package,
once gateways route `timeseries/query` (gateway 0.7.0-prod.5 and later do). Each switch to
it is logged as a warning on the `beacontower.timeseries` logger, which, like all of this
package's logging, is shown once the application configures logging (for instance with
`logging.basicConfig()`).

The frames are the same, as compared read by read against timeseries API 0.2.15, except
here:

| | Through `timeseries/get` |
|---|---|
| Model version | Not kept to: the readings of every model id are read, as with `match_model=False` |
| Component | A signal that a component other than the one read also reports is refused (`ValueError`) |
| Types | `telemetry` and `propertyReported` only; properties need timeseries API 0.2.16 |
| `dump_values` | Refused (`NotImplementedError`) |
| The reading before a period | Looked for at most ten years back |
| Now, for the time-weighted average | The client's clock |

A read takes more requests this way: the signal's newest reading, the period (in parts
where it holds more readings than one answer does), and for the value as of a time or a
time-weighted average whose period does not start with a reading, the reading before it.

## API providers

Beacon Tower's API provider brings in data no device measures: weather at a position
(Open-Meteo), day-ahead electricity prices in a bidding zone (ENTSO-E) and exchange rates
against SEK (the Riksbank). Each environment switches the sources on that it uses.
`ApiProvidersClient` shows which ones are on, lists their instances, and makes and removes them,
all through the API.

```python
from beacontower.apiproviders import ApiProvidersClient, Entsoe, OpenMeteo, Riksbank

providers = ApiProvidersClient(bt)  # a BeaconTowerClient, as above

status = providers.status()
for source in status.sources:
    print(source.name, source.state, source.detail, source.devices)
# openmeteo enabled Open-Meteo (...), every 01:00:00 {'ok': 3, 'pending': 0, ...}

# The weather in Malmö, and the day-ahead prices of bidding zone SE4.
weather = providers.ensure(OpenMeteo(latitude=55.605, longitude=13.0038, history_days=30), wait=True)
# Sweden's bidding zones: "SE1" (Luleå), "SE2" (Sundsvall), "SE3" (Stockholm), "SE4" (Malmö).
prices = providers.ensure(Entsoe(bidding_zone="SE4"), wait=True)
for instance in providers.instances():
    print(instance.id, instance.settings, instance.health, instance.last_success_at)

providers.remove(weather.id)  # stops polling; the asset and its data stay unless delete_asset=True
```

An instance is a provider client, plus an asset with the same id on the source's model, bound
to the client. The asset's desired properties hold `source`, which selects the source, and the
source's settings; the platform hands them to the client (`instance.desired`). The provider
reads nothing from tags. The asset holds the data: read it like any asset's (`asset_id` and `model_id` are on
the instance).

| Method | Does |
|---|---|
| `status()` | whether the provider is registered and reporting, and per source its state (`enabled`, `disabled`, `invalid`, or `unknown` without a status device), what it polls, its instances by health, and whether the platform has its model |
| `instances(source=None)` | every instance, or one source's, with its settings, locked identity, `config_error`, last poll, history and units |
| `get(id)`, `find(source)` | one instance, by id or by its identity settings (an Open-Meteo position, an ENTSO-E zone) |
| `create(source, ...)` | the client and its provisioning, the asset, the binding, then the settings as desired properties; undone when a step fails; `wait=True` returns after the first successful poll |
| `ensure(source, ...)` | `find`, else `create`: Open-Meteo bills per position, so reuse one |
| `remove(id, delete_asset=False)` | unprovisions (the provider stops polling) and deletes the client |
| `wait_for_first_poll(id)` | raises `InstanceConfigError` with the provider's reason when it does not poll the instance |
| `create_status_device()` | once per environment: the client the provider reports the sources' states to |

Settings are checked before anything is sent: a position in range, history up to 3660 days,
Open-Meteo variables the model has a channel for, a writable property on the model for each
setting, an instance id without a dot. A source's
identity settings (an Open-Meteo position, an ENTSO-E zone) are locked by the provider at the
first successful poll; to change them, remove the instance and make another. The platform's
`enabled` flag on a client does not stop the provider from polling it; `remove` does.

### Adding a source

Each source is a class. A new one subclasses `Source` with its name (the value of the property
`source`), its model and the settings that identify an instance, and declares its settings as
fields, named as the model's properties in snake_case. It registers itself: `instances()` reads it from then on, and `create` sends it.

```python
from typing import ClassVar
from beacontower.apiproviders import Source


class Nordpool(Source):
    name: ClassVar[str] = "nordpool"
    model_id: ClassVar[str] = "dtmi:apiproviders_nordpool;1.2"
    identity: ClassVar[tuple[str, ...]] = ("area",)

    area: str
```

A source the package has no class for is still listed by `status()` and `instances()`, its
settings as an `OtherSource` holding the desired properties as they are.

### Testing against an environment

`tests/apiproviders/test_apiproviders_live.py` runs against a real Beacon Tower when
`BEACONTOWER_URL` (the API's address) and `BEACONTOWER_TOKEN` (or `BEACONTOWER_USER` and
`BEACONTOWER_PASSWORD`) are set; it makes one ENTSO-E instance, reads its prices back and removes
it. `BEACONTOWER_VERIFY=false` accepts a self-signed certificate, and `BEACONTOWER_ORGANIZATION`
names the organization when the login sees several.

## Versions

Every merge to `main` is a release on PyPI. Versions follow calendar versioning,
`YYYY.M.D.Rev`: `2026.11.24.1` is the first release of that day, `2026.11.24.2` the second
(see `VERSIONING.md`). Each release is tagged `vYYYY.M.D.Rev` on GitHub, with its notes. An
install from a git checkout reports `0.0.0+local`, because there the commit is the version.

## License

MIT, see `LICENSE`.
