import csv
import io

from .models import Item


def load_items(text):
    """Parse CSV text with columns name,quantity,unit_price into Items."""
    reader = csv.DictReader(io.StringIO(text))
    return [Item(row["name"], int(row["quantity"]), float(row["unit_price"])) for row in reader]
