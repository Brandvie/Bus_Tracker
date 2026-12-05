"""Security and contract tests for the Bus Tracker backend. Run:  python -m pytest -q"""
import hashlib
import os
import sys
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

API_KEY = "test-device-key-1234567890"
os.environ["API_KEY"] = API_KEY
os.environ["DRIVER_USERNAME"] = "driver"
os.environ["DRIVER_PASSWORD"] = "driver-pass-12345"
os.environ["PASSENGER_USERNAME"] = "passenger"
os.environ["PASSENGER_PASSWORD"] = "passenger-pass-12345"
os.environ["COOKIE_SECURE"] = "false"

# a fake front end folder, to test that only pages/css/js are served
FRONT = Path(tempfile.mkdtemp())
(FRONT / "css").mkdir()
(FRONT / "js").mkdir()
(FRONT / "dev").mkdir()
(FRONT / "index.html").write_text("<html>passenger page</html>")
(FRONT / "login.html").write_text("<html>login page</html>")
(FRONT / "timetable.html").write_text("<html>timetable page</html>")
(FRONT / "map.html").write_text("<html>map page</html>")
(FRONT / "css" / "styles.css").write_text("body{}")
(FRONT / "js" / "api.js").write_text("export {}")
(FRONT / "dev" / "mock_server.py").write_text("SECRET_DEMO = 'driver-demo'")
os.environ["FRONTEND_DIR"] = str(FRONT)

import database  # noqa: E402
import main  # noqa: E402
from routes import auth as auth_routes  # noqa: E402

EVENT = {"event_id": "evt-12345678", "camera_id": "USB_CAM_01",
         "direction": "in", "quantity": 1}
KEY = {"X-API-Key": API_KEY}
BUS = "DKIT_BUS_01"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE_NAME", tmp_path / "test.db")
    auth_routes.failures.clear()
    with TestClient(main.app) as c:
        yield c


def login_as(client, who):
    pw = {"driver": "driver-pass-12345", "passenger": "passenger-pass-12345"}
    r = client.post("/api/login", json={"username": who, "password": pw[who]})
    assert r.status_code == 200, r.text
    return r


# ---- device API key (the Raspberry Pi) ----
def test_camera_event_needs_api_key(client):
    assert client.post("/api/camera/event", json=EVENT).status_code == 401
    r = client.post("/api/camera/event", json=EVENT,
                    headers={"X-API-Key": "wrong-key-wrong-key-wrong"})
    assert r.status_code == 401


def test_camera_event_with_key_and_duplicate(client):
    r = client.post("/api/camera/event", json=EVENT, headers=KEY)
    assert r.status_code == 200 and r.json()["current_passengers"] == 1
    r = client.post("/api/camera/event", json=EVENT, headers=KEY)
    assert r.json()["duplicate"] is True
    assert r.json()["current_passengers"] == 1


def test_camera_event_validation(client):
    for bad in (dict(EVENT, direction="sideways"),
                dict(EVENT, event_id="x'; DROP TABLE buses;--"),
                dict(EVENT, quantity=1000)):
        assert client.post("/api/camera/event", json=bad,
                           headers=KEY).status_code == 422


def test_movement_needs_api_key(client):
    body = {"direction": "in", "quantity": 1}
    url = f"/api/occupancy/{BUS}/movement"
    assert client.post(url, json=body).status_code == 401
    assert client.post(url, json=body, headers=KEY).status_code == 200


# ---- login / logout / me (docs/frontend-api-contract.md) ----
def test_login_contract_and_cookie_flags(client):
    r = login_as(client, "driver")
    assert r.json() == {"username": "driver", "role": "driver"}
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    assert r.cookies.get("sid")


def test_secure_flag_when_https(client, monkeypatch):
    monkeypatch.setenv("COOKIE_SECURE", "true")
    r = client.post("/api/login", json={
        "username": "driver", "password": "driver-pass-12345"})
    assert "secure" in r.headers["set-cookie"].lower()


def test_me_needs_login(client):
    assert client.get("/api/me").status_code == 401
    login_as(client, "passenger")
    assert client.get("/api/me").json() == {
        "username": "passenger", "role": "passenger"}


def test_wrong_credentials_same_answer(client):
    a = client.post("/api/login", json={
        "username": "driver", "password": "wrong-password-1"})
    b = client.post("/api/login", json={
        "username": "nobody", "password": "whatever-12345"})
    assert a.status_code == b.status_code == 401
    assert a.json() == b.json()


def test_login_is_rate_limited(client):
    bad = {"username": "driver", "password": "bad-password-x"}
    codes = [client.post("/api/login", json=bad).status_code for _ in range(6)]
    assert codes[:5] == [401] * 5 and codes[5] == 429
    good = {"username": "driver", "password": "driver-pass-12345"}
    assert client.post("/api/login", json=good).status_code == 429


def test_logout_really_ends_the_session(client):
    sid = login_as(client, "driver").cookies.get("sid")
    assert client.post("/api/logout").status_code == 204
    assert client.get("/api/me").status_code == 401
    client.cookies.set("sid", sid)            # replay the old cookie
    assert client.get("/api/me").status_code == 401


def test_expired_session_rejected(client):
    login_as(client, "driver")
    connection = database.get_connection()
    connection.execute("UPDATE sessions SET expires_at = '2000-01-01T00:00:00+00:00'")
    connection.commit()
    connection.close()
    assert client.get("/api/me").status_code == 401


def test_nothing_secret_stored_in_plain_text(client):
    sid = login_as(client, "driver").cookies.get("sid")
    connection = database.get_connection()
    users = connection.execute("SELECT password_hash FROM users").fetchall()
    sessions = connection.execute("SELECT token_hash FROM sessions").fetchall()
    connection.close()
    assert all(u["password_hash"].startswith("pbkdf2_sha256$") for u in users)
    assert all("pass-12345" not in u["password_hash"] for u in users)
    assert sessions[0]["token_hash"] == hashlib.sha256(sid.encode()).hexdigest()
    assert sid not in sessions[0]["token_hash"]


def test_forged_cookie_rejected(client):
    client.cookies.set("sid", "not-a-real-session")
    assert client.get("/api/me").status_code == 401
    assert client.get("/api/buses/").status_code == 401


# ---- roles ----
def test_everything_needs_login(client):
    for url in ("/api/buses/", f"/api/buses/{BUS}", f"/api/occupancy/{BUS}",
                f"/api/occupancy/{BUS}/history", "/api/schedule/",
                "/api/locations/stops"):
        assert client.get(url).status_code == 401, url
    assert client.post(f"/api/occupancy/{BUS}/reset").status_code == 401


def test_passenger_can_read_but_not_change(client):
    login_as(client, "passenger")
    assert client.get("/api/buses/").status_code == 200
    assert client.get(f"/api/occupancy/{BUS}").status_code == 200
    assert client.get("/api/schedule/").status_code == 200
    assert client.post(f"/api/occupancy/{BUS}/reset").status_code == 403
    assert client.post(f"/api/occupancy/{BUS}/count",
                       json={"current_passengers": 3}).status_code == 403
    assert client.post(f"/api/buses/{BUS}/capacity",
                       json={"capacity": 30}).status_code == 403
    assert client.get(f"/api/camera/events/{BUS}").status_code == 403


def test_driver_can_manage(client):
    login_as(client, "driver")
    assert client.post(f"/api/occupancy/{BUS}/count",
                       json={"current_passengers": 7}).status_code == 200
    assert client.post(f"/api/occupancy/{BUS}/reset").status_code == 200
    assert client.get(f"/api/camera/events/{BUS}").status_code == 200


def test_device_key_is_not_a_login(client):
    assert client.post(f"/api/occupancy/{BUS}/reset",
                       headers=KEY).status_code == 401
    assert client.get("/api/buses/", headers=KEY).status_code == 401


# ---- capacity route ----
def test_capacity_driver_only_and_validated(client):
    login_as(client, "driver")
    for bad in (0, 201, -5, "abc", 12.5):
        assert client.post(f"/api/buses/{BUS}/capacity",
                           json={"capacity": bad}).status_code == 422, bad
    assert client.post("/api/buses/NOPE/capacity",
                       json={"capacity": 30}).status_code == 404
    r = client.post(f"/api/buses/{BUS}/capacity", json={"capacity": 40})
    assert r.status_code == 200 and r.json()["capacity"] == 40


def test_capacity_lowers_the_count_if_needed(client):
    for _ in range(8):
        client.post(f"/api/occupancy/{BUS}/movement",
                    json={"direction": "in", "quantity": 1}, headers=KEY)
    login_as(client, "driver")
    r = client.post(f"/api/buses/{BUS}/capacity", json={"capacity": 5})
    assert r.json()["current_passengers"] == 5
    assert r.json()["crowd_status"] == "Full"


# ---- crowd status uses percentages, like the front end ----
def test_crowd_status_percentages(client):
    from occupancy import calculate_crowd_status as s
    assert s(0, 40) == "Quiet" and s(19, 40) == "Quiet"
    assert s(20, 40) == "Busy" and s(39, 40) == "Busy"
    assert s(40, 40) == "Full" and s(25, 25) == "Full"
    assert s(12, 25) == "Quiet" and s(13, 25) == "Busy"


# ---- front end is served, but only the safe parts ----
def test_frontend_served_same_origin(client):
    assert "passenger page" in client.get("/").text
    assert "login page" in client.get("/login.html").text
    assert client.get("/css/styles.css").status_code == 200
    assert client.get("/js/api.js").status_code == 200
    assert client.get("/dev/mock_server.py").status_code == 404
    assert client.get("/%2e%2e/%2e%2e/etc/passwd").status_code == 404


def test_no_cors_for_other_websites(client):
    r = client.get("/api/health", headers={"Origin": "http://evil.example"})
    assert "access-control-allow-origin" not in r.headers


def test_security_headers(client):
    r = client.get("/api/health")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["cache-control"] == "no-store"


def test_server_refuses_weak_api_key(monkeypatch):
    import auth
    monkeypatch.setenv("API_KEY", "short")
    with pytest.raises(RuntimeError):
        auth.check_settings()


# ---- camera "alive" information (motion + last event time) ----
def _bus(client):
    return client.get(f"/api/occupancy/{BUS}").json()


def test_camera_never_connected(client):
    login_as(client, "driver")
    bus = _bus(client)
    assert bus["motion_detected"] == 0
    assert bus["camera_status"] == "Not connected"
    assert bus["camera_last_updated"] is None


def test_camera_event_sets_motion_and_time(client):
    client.post("/api/camera/event", json=EVENT, headers=KEY)
    login_as(client, "passenger")
    for bus in (_bus(client), client.get("/api/buses/").json()[0]):
        assert bus["motion_detected"] == 1
        assert bus["camera_status"] == "Connected"
        assert bus["camera_last_updated"]


def test_motion_clears_and_camera_goes_quiet(client):
    from datetime import datetime, timedelta, timezone
    client.post("/api/camera/event", json=EVENT, headers=KEY)
    login_as(client, "driver")

    def set_age(seconds):
        t = (datetime.now(timezone.utc) - timedelta(seconds=seconds)).isoformat()
        connection = database.get_connection()
        connection.execute("UPDATE buses SET camera_last_updated = ?", (t,))
        connection.commit()
        connection.close()

    set_age(20)     # older than 10 s, newer than 30 s
    bus = _bus(client)
    assert bus["motion_detected"] == 0 and bus["camera_status"] == "Connected"
    set_age(120)    # camera silent for 2 minutes
    assert _bus(client)["camera_status"] == "No signal"


def test_duplicate_event_does_not_refresh_camera_time(client):
    client.post("/api/camera/event", json=EVENT, headers=KEY)
    login_as(client, "driver")
    first = _bus(client)["camera_last_updated"]
    client.post("/api/camera/event", json=EVENT, headers=KEY)
    assert _bus(client)["camera_last_updated"] == first


# ---- new pages ----
def test_timetable_and_map_pages_are_served(client):
    assert "timetable page" in client.get("/timetable.html").text
    assert "map page" in client.get("/map.html").text
