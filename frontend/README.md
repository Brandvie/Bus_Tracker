# Front end (Hafid)

Login, passenger and driver pages for the Bus Tracker. Plain HTML, CSS and JavaScript, no build step.

| File | What it is |
|---|---|
| `index.html`, `js/passenger.js` | Passenger home: next bus, Quiet / Busy / Full, seats available, wheelchair space, later buses |
| `driver.html`, `js/driver.js` | Driver dashboard: passengers, capacity alert, reset count, set capacity, sensor status |
| `login.html`, `js/login.js` | Sign in, then go to the driver or passenger page |
| `js/ui.js` | Shared pieces: wheelchair icon, "What the labels mean", Account dialog |
| `js/api.js` | All API calls, the 401/403 handling and the crowd thresholds, in one place |
| `css/styles.css` | Shared styles (light passenger theme, dark driver theme) |
| `dev/mock_server.py` | Fake API for trying the pages without the back end, with an optional login mode |

The pages refresh every 5 seconds. The API they use is in `../docs/frontend-api-contract.md`.

## Security in the front end
- Every page has a Content-Security-Policy (own scripts and styles only, requests only to our own server).
- Server text is shown with `textContent`, never as HTML.
- Pages go to the login page on a 401 and only follow `?next=` to our own pages.
- The session cookie is `HttpOnly`, so JavaScript never sees it. No keys or passwords are stored in the front end.

## Run with the real back end

    cd backend
    pip install -r requirements.txt
    uvicorn main:app --reload

Needs MongoDB running and `backend/.env` (copy `.env.example`). The back end must serve `../frontend` (see the API notes).

## Try it without the back end

    cd frontend
    python dev/mock_server.py            # no login, like the back end today
    python dev/mock_server.py --auth     # with login (driver / driver-demo, passenger / passenger-demo)

Open http://localhost:8080/ . The mock accounts are for testing only.
