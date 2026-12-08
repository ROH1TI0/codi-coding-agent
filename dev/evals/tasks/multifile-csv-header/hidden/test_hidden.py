from csvtools.parser import column, column_mean
from csvtools.reader import read_rows


def test_columns():
    text = "name,value\na,1\nb,2\nc,3\n"
    assert column(text, "value") == [1.0, 2.0, 3.0]
    assert column_mean(text, "value") == 2.0
    assert read_rows(text) == [["a", "1"], ["b", "2"], ["c", "3"]]
    assert column("value\n", "value") == []
