from inventory.models import Item
from inventory.report import total_value


def test_total_value_with_items():
    assert total_value([Item("bolt", 3, 0.5)]) == 1.5
