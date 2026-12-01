"""The newest value of every signal and property of a few assets, of any kind."""

from _common import connect

from beacontower.timeseries import TelemetryClient

bt = connect()
telemetry = TelemetryClient.from_beacon_tower_client(bt)

assets = bt.get_assets()
if not assets:
    raise SystemExit("This login sees no assets.")
# What to read: the first asset's model, and up to five of the assets on that model.
# With your own data you would name the assets and the signals instead.
model = bt.get_model(assets[0].model_id)
names = [name for interface in model.model_data for name in (*interface.telemetry, *interface.properties)]
same_model = [asset for asset in assets if asset.model_id == model.id][:5]

latest = telemetry.get_latest_values([asset.id for asset in same_model], names)
print(f"{len(latest)} values of {len(same_model)} assets on {model.display_name}")
for row in latest.itertuples():
    print(f"  {row.asset_id}  {row.timeseries_name} = {row.value!r}  ({row.type}, {row.time:%Y-%m-%d %H:%M} UTC)")
