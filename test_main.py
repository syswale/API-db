import psycopg
from fastapi.testclient import TestClient

import main

client = TestClient(main.app)


class FakeResult:
    def __init__(self, rows):
        self._rows = rows

    def fetchone(self):
        return self._rows[0]

    def fetchall(self):
        return self._rows


class FakeConn:
    def __init__(self, rows=None):
        self.rows = rows or []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, query, params=None):
        return FakeResult(self.rows)


def test_health_ok(monkeypatch):
    monkeypatch.setattr(main, "db", lambda: FakeConn([(1,)]))
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_health_database_down(monkeypatch):
    def boom():
        raise psycopg.OperationalError("db down")

    monkeypatch.setattr(main, "db", boom)
    r = client.get("/health")
    assert r.status_code == 503
    assert r.json() == {"detail": "database unavailable"}


def test_create_item(monkeypatch):
    monkeypatch.setattr(main, "db", lambda: FakeConn([(1, "milk")]))
    r = client.post("/items", json={"name": "milk"})
    assert r.status_code == 201
    assert r.json() == {"id": 1, "name": "milk"}


def test_create_item_requires_name():
    r = client.post("/items", json={})
    assert r.status_code == 422


def test_list_items(monkeypatch):
    monkeypatch.setattr(main, "db", lambda: FakeConn([(1, "a"), (2, "b")]))
    r = client.get("/items")
    assert r.json() == [{"id": 1, "name": "a"}, {"id": 2, "name": "b"}]

def test_deliberate_failure():
    assert 1 + 1 == 3
