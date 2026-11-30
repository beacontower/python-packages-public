"""The tags assets carry, and the assets that carry one of them."""

from collections import Counter

from _common import connect

bt = connect()
assets = bt.get_assets()
in_use = Counter(tag for asset in assets for tag in asset.tags)
print(f"{len(assets)} assets, {len(in_use)} tags in use")
for tag, count in in_use.most_common(10):
    print(f"  {tag}: {count} assets")

if in_use:
    tag = next(iter(in_use))  # a "key:value" string, such as "site:north"
    key = tag.split(":", 1)[0]
    print(f"\nAssets tagged {tag}:")
    for asset in bt.get_assets(tags=[tag])[:10]:
        print(f"  {asset.id}  {asset.display_name}  {key} = {asset.tag(key)}")
