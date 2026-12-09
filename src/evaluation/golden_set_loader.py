import yaml
from src.core.models import GoldenItem
from src.core.paths import GOLDEN_SET_PATH

def golden_set_loader():
    with open(GOLDEN_SET_PATH, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)

    items = data["items"]
    golden_items = [GoldenItem(**item) for item in items]

    return golden_items
