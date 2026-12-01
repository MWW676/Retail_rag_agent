import yaml
from pathlib import Path
from src.core.models import GoldenItem

def golden_set_loader():
    file_path = Path(__file__).parent.parent.parent / "data" / "eval" / "golden_set.yaml"
    with open(file_path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)

    items = data["items"]
    golden_items = [GoldenItem(**item) for item in items]

    return golden_items
