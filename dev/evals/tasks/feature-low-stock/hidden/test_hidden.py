from store import Store


def test_low_stock():
    store = Store()
    store.add("bolts", 5)
    store.add("nuts", 2)
    store.add("axles", 2)
    store.add("gears", 9)
    store.remove("gears", 9)
    assert store.low_stock(5) == [("gears", 0), ("axles", 2), ("nuts", 2)]
    assert store.low_stock(0) == []
