from inventory.loader import load_items
from inventory.report import most_valuable, total_value

CSV = "name,quantity,unit_price\nbolt,3,0.5\nnut,10,0.1\n"


def test_loaded_totals():
    items = load_items(CSV)
    assert total_value(items) == 2.5
    assert isinstance(items[0].quantity, int) and items[0].quantity == 3
    assert most_valuable(items).name == "bolt"
