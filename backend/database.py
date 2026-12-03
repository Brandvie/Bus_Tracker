
import sqlite3
from pathlib import Path

# Keep the database in the backend folder
DATABASE_NAME = Path(__file__).resolve().parent / "bus_tracker.db"


def get_connection():
    connection = sqlite3.connect(DATABASE_NAME)
    connection.row_factory = sqlite3.Row
    return connection


def initialize_database():

    connection = get_connection()
    cursor = connection.cursor()

    # Create buses table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS buses (
            bus_id TEXT PRIMARY KEY,
            capacity INTEGER NOT NULL,
            current_passengers INTEGER DEFAULT 0,
            crowd_status TEXT DEFAULT 'Quiet',
            motion_detected BOOLEAN DEFAULT 0,
            active BOOLEAN DEFAULT 1,
            sensor_id TEXT,
            sensor_status TEXT DEFAULT 'Not connected',
            sensor_last_updated TEXT
        )
    """)

    # Create occupancy history table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS occupancy (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            bus_id TEXT NOT NULL,
            current_passengers INTEGER,
            crowd_status TEXT,
            timestamp TEXT
        )
    """)

    # Create sensor readings table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS sensor_readings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            bus_id TEXT NOT NULL,
            sensor_id TEXT,
            motion_detected BOOLEAN,
            timestamp TEXT
        )
    """)

    # Add missing columns to existing databases
    # This preserves existing records.
    bus_columns = {
        row["name"]
        for row in cursor.execute("PRAGMA table_info(buses)").fetchall()
    }

    if "sensor_id" not in bus_columns:
        cursor.execute("ALTER TABLE buses ADD COLUMN sensor_id TEXT")

    if "sensor_status" not in bus_columns:
        cursor.execute(
            "ALTER TABLE buses ADD COLUMN sensor_status TEXT DEFAULT 'Not connected'"
        )

    if "sensor_last_updated" not in bus_columns:
        cursor.execute(
            "ALTER TABLE buses ADD COLUMN sensor_last_updated TEXT"
        )

    sensor_columns = {
        row["name"]
        for row in cursor.execute("PRAGMA table_info(sensor_readings)").fetchall()
    }

    if "sensor_id" not in sensor_columns:
        cursor.execute(
            "ALTER TABLE sensor_readings ADD COLUMN sensor_id TEXT"
        )

    # Add default bus if it doesn't exist
    cursor.execute("""
        INSERT OR IGNORE INTO buses (
            bus_id,
            capacity,
            current_passengers,
            crowd_status
        )
        VALUES (?, ?, ?, ?)
    """, ("DKIT_BUS_01", 25, 0, "Quiet"))

    connection.commit()
    connection.close()

    print("SQLite database initialized successfully!")
