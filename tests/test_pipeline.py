import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

import pytest
import requests
import pandas as pd

import config, extract, load
from transform import transform_data, validate_data, COLUMNS

CITY = {"name": "Cairo", "lat": 30.04, "lon": 31.23}


class Resp:
    def __init__(self, status=200, data=None, headers=None, bad_json=False):
        self.status_code, self._data, self.headers, self.bad_json = status, data, headers or {}, bad_json
    def json(self):
        if self.bad_json:
            raise ValueError("bad json")
        return self._data


def sample(i=360630, dt=1766000000, country="EG", humidity=40):
    return {"id": i, "name": " Cairo ", "sys": {"country": country},
            "coord": {"lat": 30.04, "lon": 31.23},
            "main": {"temp": 20.5, "feels_like": 19.0, "temp_min": 19, "temp_max": 22,
                     "humidity": humidity, "pressure": 1015},
            "wind": {"speed": 3.2}, "clouds": {"all": 10},
            "weather": [{"main": "Clear", "description": "clear sky"}], "dt": dt}


@pytest.fixture
def sleeps(monkeypatch):
    calls = []
    monkeypatch.setattr(extract.time, "sleep", lambda s: calls.append(s))
    return calls


def patch_get(monkeypatch, responses):
    seq = list(responses)
    calls = {"n": 0}
    def fake_get(url, params=None, timeout=None):
        assert timeout == 10
        r = seq[min(calls["n"], len(seq) - 1)]
        calls["n"] += 1
        if isinstance(r, Exception):
            raise r
        return r
    monkeypatch.setattr(extract.requests, "get", fake_get)
    return calls


def test_tc01_success(monkeypatch, sleeps):
    patch_get(monkeypatch, [Resp(200, sample())])
    assert extract.request_with_retry(CITY, "k")["id"] == 360630


def test_tc02_invalid_key_stops(monkeypatch, sleeps):
    patch_get(monkeypatch, [Resp(401)])
    with pytest.raises(extract.AuthenticationError):
        extract.request_with_retry(CITY, "bad")


@pytest.mark.parametrize("status", [400, 404])
def test_tc03_permanent_error_no_retry(monkeypatch, sleeps, status):
    calls = patch_get(monkeypatch, [Resp(status)])
    assert extract.request_with_retry(CITY, "k") is None
    assert calls["n"] == 1 and sleeps == []


def test_tc04_429_respects_retry_after(monkeypatch, sleeps):
    patch_get(monkeypatch, [Resp(429, headers={"Retry-After": "5"}), Resp(200, sample())])
    assert extract.request_with_retry(CITY, "k") is not None
    assert sleeps == [5]


def test_tc04_retry_after_capped(monkeypatch, sleeps):
    patch_get(monkeypatch, [Resp(429, headers={"Retry-After": "9999"}), Resp(200, sample())])
    extract.request_with_retry(CITY, "k")
    assert sleeps == [config.MAX_RETRY_AFTER]


@pytest.mark.parametrize("status", [502, 503, 504])
def test_tc05_5xx_retry_policy(monkeypatch, sleeps, status):
    calls = patch_get(monkeypatch, [Resp(status)])
    assert extract.request_with_retry(CITY, "k") is None
    assert calls["n"] == 4 and sleeps == [2, 4, 8]


def test_tc06_timeout_then_success(monkeypatch, sleeps):
    patch_get(monkeypatch, [requests.Timeout(), requests.ConnectionError(), Resp(200, sample())])
    assert extract.request_with_retry(CITY, "k") is not None
    assert sleeps == [2, 4]


def test_invalid_json_skipped(monkeypatch, sleeps):
    patch_get(monkeypatch, [Resp(200, bad_json=True)])
    assert extract.request_with_retry(CITY, "k") is None


def test_all_cities_fail_returns_empty(monkeypatch, sleeps, tmp_path):
    monkeypatch.setenv("OPENWEATHER_API_KEY", "k")
    monkeypatch.setattr(extract.config, "RAW_FILE", tmp_path / "raw.json")
    patch_get(monkeypatch, [Resp(404)])
    assert extract.extract_weather_data() == []
    assert not (tmp_path / "raw.json").exists()


def test_transform_shape_and_values():
    df = transform_data([sample()])
    assert list(df.columns) == COLUMNS and len(COLUMNS) == 18
    assert df.loc[0, "CityName"] == "Cairo"
    assert df.loc[0, "TemperatureDifference"] == 1.5
    assert df.loc[0, "ObservationDateTime"] == pd.Timestamp("2025-12-17 19:33:20")


def test_duplicates_removed_in_pandas():
    assert len(transform_data([sample(), sample()])) == 1


def test_tc07_invalid_records_rejected():
    bad = [sample(country="US"), sample(i=2, humidity=150), {"foo": "bar"}, sample(i=3, dt=1766000100)]
    valid, rejected = validate_data(transform_data(bad))
    assert len(valid) == 1 and len(rejected) == 3
    assert "RejectionReason" in rejected.columns


# ---- fake DB emulating the UNIQUE constraint / table
class FakeCursor:
    def __init__(self, db, fail_on_insert=False):
        self.db, self.fail, self._row = db, fail_on_insert, None
    def execute(self, sql, params=None):
        if sql.startswith("SELECT"):
            self._row = (1,) if (params[0], params[1]) in self.db.rows else None
        else:
            if self.fail:
                raise RuntimeError("boom")
            self.db.pending[(params[0], params[COLUMNS.index("ObservationDateTime")])] = params
    def fetchone(self):
        return self._row
    def close(self):
        pass


class FakeConn:
    def __init__(self, rows=None, fail=False):
        self.rows, self.pending, self.fail = rows if rows is not None else {}, {}, fail
        self.committed = self.rolled_back = self.closed = False
    def cursor(self):
        return FakeCursor(self, self.fail)
    def commit(self):
        self.rows.update(self.pending); self.pending = {}; self.committed = True
    def rollback(self):
        self.pending = {}; self.rolled_back = True
    def close(self):
        self.closed = True


def test_tc08_idempotent_replay():
    valid, _ = validate_data(transform_data([sample(i=1), sample(i=2)]))
    db = {}
    results = [load.load_data(valid, FakeConn(db)) for _ in range(3)]
    assert results[0] == {"inserted": 2, "skipped": 0}
    assert results[1] == results[2] == {"inserted": 0, "skipped": 2}
    assert len(db) == 2


def test_new_rows_still_inserted_and_old_untouched():
    db = {}
    v1, _ = validate_data(transform_data([sample(i=1), sample(i=2)]))
    load.load_data(v1, FakeConn(db))
    before = dict(db)
    v2, _ = validate_data(transform_data([sample(i=1), sample(i=2), sample(i=3)]))
    res = load.load_data(v2, FakeConn(db))
    assert res == {"inserted": 1, "skipped": 2} and len(db) == 3
    assert all(db[k] == before[k] for k in before)   # original LoadDateTime preserved


def test_tc09_connection_failure(monkeypatch):
    monkeypatch.setattr(load, "get_connection",
                        lambda: (_ for _ in ()).throw(load.DatabaseConnectionError("x")))
    valid, _ = validate_data(transform_data([sample()]))
    with pytest.raises(load.DatabaseConnectionError):
        load.load_data(valid)


def test_tc10_insert_error_rolls_back():
    conn = FakeConn(fail=True)
    valid, _ = validate_data(transform_data([sample()]))
    with pytest.raises(RuntimeError):
        load.load_data(valid, conn)
    assert conn.rolled_back and not conn.committed and conn.closed and conn.rows == {}
