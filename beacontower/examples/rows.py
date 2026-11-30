"""A day of a signal's readings for several assets at once, and the properties one reported."""

from datetime import timedelta

from _common import connect, find_signal

from beacontower.timeseries import TelemetryClient

bt = connect()
telemetry = TelemetryClient.from_beacon_tower_client(bt)
asset, name, newest = find_signal(bt, telemetry)

# The same signal of every asset on the model, in one call.
alike = [other.id for other in bt.get_assets() if other.model_id == asset.model_id][:20]
rows = telemetry.get_rows(alike, name, newest - timedelta(days=1), newest)
print(f"{name}: {len(rows)} readings of {rows['asset_id'].nunique()} assets in the day before {newest:%Y-%m-%d %H:%M} UTC")
print(rows.tail(5))

# Properties hold values of any kind; `types` picks what the asset reported or what was asked of it.
properties = [prop for interface in bt.get_model(asset.model_id).model_data for prop in interface.properties]
reported = telemetry.get_rows(asset.id, properties, newest - timedelta(days=30), newest, types=["propertyReported"])
print(f"\n{asset.display_name}: {len(reported)} property values reported in 30 days")
print(reported.tail(5))
