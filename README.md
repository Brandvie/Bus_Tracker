# Bus Tracker

An IoT system that tells passengers how full a bus is before they board, and shows the driver the passenger count, capacity and camera status.

Group SD3b-G5 (team AAB), Dundalk Institute of Technology.
GitHub: https://github.com/Brandvie/Bus_Tracker

## How it works

1. A USB webcam on a Raspberry Pi looks at the bus door. `people_counter.py` (OpenCV) counts people crossing a virtual line and decides IN or OUT.
2. The Pi sends each IN / OUT event to the FastAPI back end over HTTP with a device API key.
3. The back end stores the data in SQLite and exposes a REST API.
4. The web pages read the API every few seconds:
   - **Passenger page** (`/`): Quiet / Busy / Full, seats left, shuttle timetable, map of the stops.
   - **Driver page** (`/driver.html`): live count, capacity, reset count, camera status and the last 10 camera events.

```
USB webcam -> Raspberry Pi (people_counter.py) -> FastAPI back end (SQLite) -> website
```

Crowd levels: under 50% of capacity is Quiet, 50-99% is Busy, 100% is Full.

Note: the first plan used IR break-beam and motion sensors, a Pi Zero 2 W, MQTT and MongoDB. The final version uses a USB webcam with OpenCV, HTTP and SQLite.

## Team

| Member | Part |
| --- | --- |
| Abdi (Abdirahman) | Hardware and software testing. Raspberry Pi people counter, login and security layer, camera events API, integration of back end and front end, driver camera feed, timetable and map pages, automated tests |
| Brandyvie (Brandon) | Back end and database: FastAPI, SQLite, schedule, locations and occupancy routes |
| Hafid | UX design and front end: passenger and driver pages, front end security rules, front end API contract |

The timetable and map ideas come from Brandon's experimental front end. The commit history shows who changed what.

## Project structure

| Folder | What is in it |
| --- | --- |
| `backend/` | FastAPI app, security code (`auth.py`), routes, database, tests |
| `frontend/` | HTML, CSS and JavaScript pages (no inline scripts) |
| `raspberry_pi/` | `people_counter.py`, the camera counter |
| `docs/` | Front end API contract |

## Security

- Login with cookie sessions: random token, only its hash is stored, 8 hour expiry, HttpOnly and SameSite=Strict cookie.
- Passwords are hashed with PBKDF2-SHA256 and a salt.
- Two roles: driver and passenger. Driver-only actions (reset, capacity, camera events) return 403 for passengers.
- The Raspberry Pi sends events with a device API key (`X-API-Key`), checked in constant time.
- Login rate limit: 5 failed tries in 5 minutes.
- Security headers on every response, a Content-Security-Policy on every page, no CORS (same origin).
- Input validation with pydantic. Server errors do not leak details.
- Secrets live only in `backend/.env`, which is not committed. The server refuses to start with a short API key.
- 29 automated tests in `backend/tests`.

## Run it

You need Python 3.

```
cd backend
pip install -r requirements.txt
copy .env.example .env
python -m uvicorn main:app --host 0.0.0.0 --port 8000
```

Edit `.env` first: an `API_KEY` of 16 or more characters and driver and passenger passwords of 10 or more characters. Then open http://localhost:8000 and sign in. Run the tests with `python -m pytest -q tests`.

## Run the camera counter on the Raspberry Pi

1. Copy `raspberry_pi/people_counter.py` to the Pi and install `opencv-python` and `python-dotenv`.
2. On the Pi, create a `.env` file next to it with `API_BASE=http://<laptop IP>:8000` and the same `API_KEY` as the back end.
3. Put the webcam up high, pointing down at the door.
4. Run `python3 people_counter.py --send` (add `--flip` if IN and OUT are swapped).

The counter retries failed sends and gives every event a unique id, so the back end never counts one event twice.

## Known limits

- The map shows the stops and the planned route as a straight line. It is not the live position of the bus.
- Stop positions on the map are approximate.
- Counting accuracy depends on camera height, light and people walking through together.
