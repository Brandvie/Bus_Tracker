import os
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

load_dotenv()

from auth import check_settings
from database import initialize_database, ensure_default_users
from routes import auth, buses, occupancy, camera, schedule, locations


app = FastAPI(
    title="DkIT Bus Tracker API",
    description="Backend API for the DkIT Bus Tracker IoT project",
    version="1.0.0"
)

# No CORS: the backend serves the web pages itself (same server), as in
# docs/frontend-api-contract.md. Pages from other websites cannot call the API.


# Basic security headers on every response
@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    if request.url.path.startswith("/api"):
        response.headers["Cache-Control"] = "no-store"
    return response


# Start-up: refuse to run with a missing or weak API key, then set up the database
@app.on_event("startup")
def startup_event():
    check_settings()
    initialize_database()
    ensure_default_users()


# Simple health check (shows nothing about the system)
@app.get("/api/health")
def health():
    return {"status": "ok"}


# Register API routes
app.include_router(auth.router)
app.include_router(buses.router)
app.include_router(occupancy.router)
app.include_router(camera.router)
app.include_router(schedule.router)
app.include_router(locations.router)


# ---- Serve the front end (Hafid's pages) from the same server ----
# Set FRONTEND_DIR in .env to the "frontend" folder. If it is not set, the
# folder next to "backend" is used. Only the pages, css and js are served,
# so the dev/ folder (mock server) is never exposed.
def mount_frontend(application, folder):
    folder = Path(folder)

    if not (folder / "index.html").exists():
        print(f"Front end not found in {folder} - API only. "
              "Set FRONTEND_DIR in .env")
        return

    for name in ("index.html", "driver.html", "login.html",
                 "timetable.html", "map.html"):
        if (folder / name).exists():
            path = "/" if name == "index.html" else f"/{name}"

            def page(file=folder / name):
                return FileResponse(file)

            application.add_api_route(path, page, include_in_schema=False)

            if name == "index.html":
                application.add_api_route(
                    "/index.html", page, include_in_schema=False
                )

    for sub in ("css", "js"):
        if (folder / sub).is_dir():
            application.mount(
                f"/{sub}", StaticFiles(directory=folder / sub), name=sub
            )


mount_frontend(
    app,
    os.getenv("FRONTEND_DIR")
    or Path(__file__).resolve().parent.parent / "frontend"
)
