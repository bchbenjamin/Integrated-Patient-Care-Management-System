import pytest
from app.core import auth


class Cursor:
    def __init__(self, fail_profile=False, duplicate=False):
        self.calls = []
        self.params = []
        self.fail_profile = fail_profile
        self.duplicate = duplicate
        self.lastrowid = 42

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, query, params):
        self.calls.append(query)
        self.params.append(params)
        if self.fail_profile and "INSERT INTO doctors" in query:
            raise RuntimeError("profile insert failed")

    def fetchone(self):
        return {"id": 1} if self.duplicate else None


class Connection:
    def __init__(self, **kwargs):
        self.cur = Cursor(**kwargs)
        self.committed = self.rolled_back = self.closed = False

    def begin(self):
        pass

    def cursor(self):
        return self.cur

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True

    def close(self):
        self.closed = True


def test_doctor_user_and_profile_commit_together(monkeypatch):
    conn = Connection()
    monkeypatch.setattr(auth, "get_connection", lambda: conn)
    monkeypatch.setattr(auth, "cache_bust", lambda: None)
    password = "".join(("Unit", "Test", "123", "!"))
    ok, _ = auth.create_doctor("doctor@example.test", password, "Dr Demo", specialty_id=1)
    assert ok and conn.committed and conn.closed
    assert sum("INSERT INTO" in q for q in conn.cur.calls) == 2
    stored_hash = conn.cur.params[1][1]
    assert stored_hash != password
    assert auth.verify_password(password, stored_hash)


def test_failed_profile_insert_rolls_back_user_insert(monkeypatch):
    conn = Connection(fail_profile=True)
    monkeypatch.setattr(auth, "get_connection", lambda: conn)
    with pytest.raises(RuntimeError, match="profile insert failed"):
        auth.create_doctor(
            "doctor@example.test", "".join(("Unit", "Test", "123", "!")), "Dr Demo", specialty_id=1
        )
    assert conn.rolled_back and not conn.committed and conn.closed


def test_duplicate_email_rolls_back_without_inserts(monkeypatch):
    conn = Connection(duplicate=True)
    monkeypatch.setattr(auth, "get_connection", lambda: conn)
    ok, message = auth.create_doctor(
        "doctor@example.test", "".join(("Unit", "Test", "123", "!")), "Dr Demo", specialty_id=1
    )
    assert not ok and "already exists" in message
    assert conn.rolled_back and not conn.committed
    assert not any("INSERT INTO" in q for q in conn.cur.calls)
