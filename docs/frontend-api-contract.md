# Front end <-> back end API

What the pages in `frontend/` use from the FastAPI back end in `backend/`. All JSON, same server (the back end serves the front end, so no CORS). Field names are translated in one place: `frontend/js/api.js`.

## Routes that exist today

| Method | Path | Used for |
|---|---|---|
| GET | `/api/buses/` | List of buses: `bus_id, capacity, current_passengers, crowd_status, motion_detected, active` |
| POST | `/api/occupancy/{bus_id}/reset` | Driver "Reset count" |
| POST | `/api/occupancy/{bus_id}/movement` | Sensor/Pi: `{"direction":"in"\|"out","quantity":1}` |

## Routes the front end needs for CA3 (security)

| Method | Path | What the front end expects |
|---|---|---|
| POST | `/api/login` | Body `{"username","password"}`. `200 {"username","role"}` and a session cookie (`HttpOnly; Secure; SameSite=Strict`). `401` if wrong. `role` is `driver` or `passenger` |
| POST | `/api/logout` | `204`, cookie cleared |
| GET | `/api/me` | `200 {"username","role"}`, or `401` when not signed in |
| POST | `/api/buses/{bus_id}/capacity` | Body `{"capacity": 1-200}`. Driver only. Then set `CAPACITY_EDITABLE = true` in `api.js` |

## How the front end reacts

| Answer | What the page does |
|---|---|
| `401` | Goes to `login.html` (and comes back to the same page after sign-in) |
| `403` | Stays on the page and says only the driver can do that |
| Network error | Shows "Cannot reach the server" and keeps the last numbers |

Every request to the API (except login and the sensor) needs the session cookie. The sensor (Raspberry Pi) sends the header `X-API-Key` instead, and the back end must check it.

When the back end has `/api/me` and `/api/login`, set `ALLOW_GUEST = false` in `frontend/js/api.js`, so no page opens without a login.

## Rules the front end follows
- Text from the server is added to the page with `textContent` only, never as HTML.
- Every page has a Content-Security-Policy: scripts and styles only from our own server, no inline scripts, requests only to our own server.
- No keys or passwords in the front end code. The session cookie is `HttpOnly`, so JavaScript can't read it.

## Notes for the back end
- Crowd level: the screens use percentages (0-49% Quiet, 50-99% Busy, 100% Full), the same as the prototype. `crowd_status` in the database uses counts (10/20/25). Pick one rule.
- Check the role on `reset` and `capacity`, validate `capacity` as a whole number from 1 to 200, and never commit `.env` (use `.env.example`).
