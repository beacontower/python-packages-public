"""Write the desired value of one property of an asset, and read it back. This WRITES.

    python examples/set_desired_property.py <asset id> <property> <value> --yes

The value is read as JSON, so ``21.5`` is a number, ``true`` a boolean and
``'{"start": "06:00"}'`` an object; anything else is taken as a string. Without ``--yes`` it
only says what it would do.
"""

import json
import sys
from datetime import UTC, datetime, timedelta

from _common import connect

from beacontower.timeseries import TelemetryClient

arguments = [argument for argument in sys.argv[1:] if argument != "--yes"]
if len(arguments) != 3:  # noqa: PLR2004 -- the asset, the property and the value
    sys.exit("Usage: python examples/set_desired_property.py <asset id> <property> <value> --yes")
asset_id, name, text = arguments
try:
    value = json.loads(text)
except ValueError:
    value = text

if "--yes" not in sys.argv:
    sys.exit(f"Would set the desired {name} of {asset_id} to {value!r}. Run again with --yes.")

bt = connect()
started = datetime.now(UTC)
# Returns once the asset's provider has taken the value; `timeout` gives it the seconds it may need.
bt.set_desired_properties(asset_id, {name: value}, timeout=120)
print(f"Set the desired {name} of {asset_id} to {value!r}.")

telemetry = TelemetryClient.from_beacon_tower_client(bt)
desired = telemetry.get_rows(asset_id, name, started - timedelta(minutes=5), types=["propertyDesired"])
print(desired.tail(3))
