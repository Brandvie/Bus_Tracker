
import sqlite3
from pathlib import Path

DATABASE_NAME = Path(__file__).resolve().parent / "bus_tracker.db"


def get_connection():
    connection = sqlite3.connect(DATABASE_NAME)
    connection.row_factory = sqlite3.Row
    return connection


def add_missing_columns(cursor, table_name, columns):
    existing_columns = {
        row["name"]
        for row in cursor.execute(
            f"PRAGMA table_info({table_name})"
        ).fetchall()
    }

    for column_name, column_definition in columns.items():
        if column_name not in existing_columns:
            cursor.execute(
                f"ALTER TABLE {table_name} ADD COLUMN "
                f"{column_name} {column_definition}"
            )


def initialize_database():
    connection = get_connection()
    cursor = connection.cursor()

    try:
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS buses (
                bus_id TEXT PRIMARY KEY,
                capacity INTEGER NOT NULL,
                current_passengers INTEGER DEFAULT 0,
                crowd_status TEXT DEFAULT 'Quiet',
                motion_detected BOOLEAN DEFAULT 0,
                active BOOLEAN DEFAULT 1,
                sensor_id TEXT,
                sensor_type TEXT,
                sensor_status TEXT DEFAULT 'Not connected',
                sensor_last_updated TEXT
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS occupancy (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                bus_id TEXT NOT NULL,
                current_passengers INTEGER,
                crowd_status TEXT,
                timestamp TEXT
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS sensor_readings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                bus_id TEXT NOT NULL,
                sensor_id TEXT,
                motion_detected BOOLEAN,
                timestamp TEXT
            )
        """)

        # Add new sensor fields to existing buses table
        add_missing_columns(cursor, "buses", {
            "sensor_id": "TEXT",
            "sensor_type": "TEXT",
            "sensor_status": "TEXT DEFAULT 'Not connected'",
            "sensor_last_updated": "TEXT"
        })

        # Add new sensor fields to existing readings table
        add_missing_columns(cursor, "sensor_readings", {
            "sensor_id": "TEXT",
            "sensor_type": "TEXT",
            "distances_mm": "TEXT"
        })

        # Add default bus if it does not already exist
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
        print("SQLite database initialized successfully!")

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()
