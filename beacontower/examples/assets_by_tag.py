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
    # Which tag to look up: the most common one here. With your own data you would name it,
    # as in bt.get_assets(tags=["site:north"]).
    tag = in_use.most_common(1)[0][0]
    key = tag.split(":", 1)[0]
    print(f"\nThe first ten assets tagged {tag}:")
    for asset in bt.get_assets(tags=[tag])[:10]:
        print(f"  {asset.id}  {asset.display_name}  {key} = {asset.tag(key)}")
