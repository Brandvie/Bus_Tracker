"""Fake Bus Tracker API so the front end can be tried without MongoDB or a login system.

Run from the frontend folder:

    python dev/mock_server.py           same routes as ../backend, no login (like the back end today)
    python dev/mock_server.py --auth    adds login, driver-only actions and an API key for the sensor

Open http://localhost:8080/  (passenger)  and  http://localhost:8080/driver.html

--auth mode (demo accounts, mock only, never real credentials):
    driver / driver-demo        role "driver"    (may reset the count and set the capacity)
    passenger / passenger-demo  role "passenger" (read only; a reset answers 403)
    The sensor must send the header  X-API-Key: dev-key  when it posts to /movement.

Simulate a sensor (PowerShell):
    Invoke-RestMethod -Method Post -Uri http://localhost:8080/api/occupancy/DKIT_BUS_01/movement `
      -Headers @{"X-API-Key"="dev-key"} -ContentType "application/json" -Body '{"direction":"in","quantity":5}'

Local testing only - never deploy this. Standard library only.
"""
import json
import secrets
import sys
from http.cookies import SimpleCookie
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AUTH = "--auth" in sys.argv
SENSOR_KEY = "dev-key"
USERS = {
    "driver": {"password": "driver-demo", "role": "driver"},
    "passenger": {"password": "passenger-demo", "role": "passenger"},
}
sessions = {}
buses = {
    "DKIT_BUS_01": {"bus_id": "DKIT_BUS_01", "capacity": 40, "current_passengers": 18, "crowd_status": "Quiet",
                    "motion_detected": False, "active": True, "eta_minutes": 3, "wheelchair_free": True},
    "DKIT_BUS_02": {"bus_id": "DKIT_BUS_02", "capacity": 40, "current_passengers": 32, "crowd_status": "Busy",
                    "motion_detected": False, "active": True, "eta_minutes": 8, "wheelchair_free": True},
    "DKIT_BUS_03": {"bus_id": "DKIT_BUS_03", "capacity": 40, "current_passengers": 40, "crowd_status": "Full",
                    "motion_detected": False, "active": True, "eta_minutes": 12, "wheelchair_free": False},
}


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=str(ROOT), **k)

    # ---- helpers
    def send_json(self, code, data=None, headers=()):
        body = b"" if data is None else json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        for key, value in headers:
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def read_body(self):
        length = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(length) or b"{}")

    def session_user(self):
        cookie = SimpleCookie(self.headers.get("Cookie", ""))
        return sessions.get(cookie["sid"].value) if "sid" in cookie else None

    def need_user(self, role=None):
        """In --auth mode: 401 if not signed in, 403 if the role is wrong. True means carry on."""
        if not AUTH:
            return True
        user = self.session_user()
        if not user:
            self.send_json(401, {"detail": "Not authenticated"})
            return False
        if role and user["role"] != role:
            self.send_json(403, {"detail": "Not allowed"})
            return False
        return True

    # ---- routes
    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/api/me":
            if not AUTH:
                return self.send_json(404, {"detail": "Not Found"})  # the real back end has no /api/me yet
            user = self.session_user()
            if not user:
                return self.send_json(401, {"detail": "Not authenticated"})
            return self.send_json(200, user)
        if path == "/api/buses/":
            if not self.need_user():
                return
            return self.send_json(200, list(buses.values()))
        if path.startswith("/api/"):
            return self.send_json(404, {"detail": "Not Found"})
        super().do_GET()

    def do_POST(self):
        path = self.path.split("?")[0]
        parts = path.strip("/").split("/")  # e.g. api occupancy DKIT_BUS_01 reset

        if path == "/api/login" and AUTH:
            data = self.read_body()
            account = USERS.get(data.get("username"))
            if not account or not secrets.compare_digest(account["password"], str(data.get("password", ""))):
                return self.send_json(401, {"detail": "Bad credentials"})
            sid = secrets.token_hex(16)
            sessions[sid] = {"username": data["username"], "role": account["role"]}
            return self.send_json(200, sessions[sid],
                                  [("Set-Cookie", f"sid={sid}; HttpOnly; SameSite=Strict; Path=/")])
        if path == "/api/logout" and AUTH:
            return self.send_json(204, None, [("Set-Cookie", "sid=; Max-Age=0; Path=/")])

        if len(parts) != 4 or parts[0] != "api":
            return self.send_json(404, {"detail": "Not Found"})
        group, bus_id, action = parts[1], parts[2], parts[3]
        bus = buses.get(bus_id)
        if not bus:
            return self.send_json(404, {"detail": "Bus not found"})

        if (group, action) == ("occupancy", "movement"):  # sent by the Raspberry Pi
            if AUTH and self.headers.get("X-API-Key") != SENSOR_KEY:
                return self.send_json(401, {"detail": "Bad API key"})
            data = self.read_body()
            step = data.get("quantity", 1) * (1 if data.get("direction") == "in" else -1)
            bus["current_passengers"] = max(0, min(bus["capacity"], bus["current_passengers"] + step))
        elif (group, action) == ("occupancy", "count"):  # manual count (the real back end has this too)
            if not self.need_user("driver"):
                return
            bus["current_passengers"] = max(0, min(bus["capacity"], int(self.read_body()["current_passengers"])))
        elif (group, action) == ("occupancy", "reset"):
            if not self.need_user("driver"):
                return
            bus["current_passengers"] = 0
        elif (group, action) == ("buses", "capacity"):
            if not self.need_user("driver"):
                return
            capacity = self.read_body().get("capacity")
            if not isinstance(capacity, int) or not 1 <= capacity <= 200:
                return self.send_json(422, {"detail": "capacity must be a whole number from 1 to 200"})
            bus["capacity"] = capacity
            bus["current_passengers"] = min(bus["current_passengers"], capacity)
        else:
            return self.send_json(404, {"detail": "Not Found"})
        self.send_json(200, bus)


if __name__ == "__main__":
    print(f"Mock API on http://localhost:8080/  ({'with login' if AUTH else 'no login'})")
    ThreadingHTTPServer(("", 8080), Handler).serve_forever()
