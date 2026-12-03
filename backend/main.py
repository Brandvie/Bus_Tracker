
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from database import initialize_database, get_connection
from routes import buses, occupancy, sensors, schedule, locations


app = FastAPI(
    title="DkIT Bus Tracker API",
    description="Backend API for the DkIT Bus Tracker IoT project",
    version="1.0.0"
)


# Allow frontend to communicate with backend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Initialise SQLite database when backend starts
@app.on_event("startup")
def startup_event():
    initialize_database()


# Backend home page
@app.get("/")
def home():
    return {
        "message": "Welcome to DkIT Bus Tracker API",
        "status": "Backend is running"
    }


# Check SQLite database connection
@app.get("/database")
def database_status():

    connection = None

    try:
        connection = get_connection()
        connection.execute("SELECT 1")

        return {
            "message": "SQLite connection successful",
            "database": "bus_tracker.db"
        }

    except Exception as e:
        return {
            "message": "SQLite connection failed",
            "error": str(e)
        }

    finally:
        if connection:
            connection.close()


# Register API routes
app.include_router(buses.router)
app.include_router(occupancy.router)
app.include_router(sensors.router)
app.include_router(schedule.router)
app.include_router(locations.router)