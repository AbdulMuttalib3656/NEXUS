from app.pipeline import validate_record, process_batch

def test_hidden_empty_batch():
    res = process_batch([])
    assert res["processed_count"] == 0
    assert res["invalid_count"] == 0

def test_hidden_large_payload():
    rec = {"id": 999, "timestamp": 500, "payload": {"data": "x" * 1000}}
    assert validate_record(rec) is True
