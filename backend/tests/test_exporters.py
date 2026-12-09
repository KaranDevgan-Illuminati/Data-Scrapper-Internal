from app.exporters import export


def test_csv():
    data, mt, ext = export("csv", [{"a": 1, "b": 2}, {"a": 3, "b": 4}])
    assert b"a,b" in data and b"1,2" in data and ext == "csv"


def test_json():
    data, mt, ext = export("json", [{"a": 1}])
    assert b'"a": 1' in data and ext == "json"


def test_md():
    data, mt, ext = export("md", [{"a": "x", "b": "y"}])
    assert b"| a | b |" in data and ext == "md"


def test_xlsx():
    data, mt, ext = export("xlsx", [{"a": 1}])
    assert data[:2] == b"PK" and ext == "xlsx"
