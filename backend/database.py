
import os
import sqlite3
from datetime import datetime, timezone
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
        # Buses table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS buses (
                bus_id TEXT PRIMARY KEY,
                capacity INTEGER NOT NULL,
                current_passengers INTEGER DEFAULT 0,
                crowd_status TEXT DEFAULT 'Quiet',
                motion_detected BOOLEAN DEFAULT 0,
                active BOOLEAN DEFAULT 1,
                camera_id TEXT,
                camera_status TEXT DEFAULT 'Not connected',
                camera_last_updated TEXT
            )
        """)

        # Occupancy history
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS occupancy (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                bus_id TEXT NOT NULL,
                current_passengers INTEGER,
                crowd_status TEXT,
                timestamp TEXT
            )
        """)

        # Camera events (one row per person entering or leaving)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS camera_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                bus_id TEXT NOT NULL,
                camera_id TEXT,
                motion_detected BOOLEAN,
                timestamp TEXT,
                event_id TEXT,
                direction TEXT,
                quantity INTEGER NOT NULL DEFAULT 1,
                confidence REAL
            )
        """)

        # Users: role is "driver" or "passenger"
        # (passwords are stored hashed, never in plain text)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                username TEXT PRIMARY KEY,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'passenger'
                    CHECK (role IN ('driver', 'passenger')),
                created_at TEXT NOT NULL
            )
        """)

        # Login sessions (only a hash of the cookie value is stored)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS sessions (
                token_hash TEXT PRIMARY KEY,
                username TEXT NOT NULL,
                expires_at TEXT NOT NULL
            )
        """)

        # Campus shuttle stops
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS shuttle_stops (
                stop_id TEXT PRIMARY KEY,
                stop_name TEXT NOT NULL,
                address TEXT,
                latitude REAL,
                longitude REAL,
                description TEXT
            )
        """)

        # Shuttle timetable
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS shuttle_timetable (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                departure_time TEXT NOT NULL,
                origin_stop_id TEXT NOT NULL,
                destination_stop_id TEXT NOT NULL,
                via_stop_ids TEXT,
                route_note TEXT,
                active BOOLEAN DEFAULT 1
            )
        """)

        # Add missing sensor columns to existing databases
        add_missing_columns(cursor, "buses", {
            "camera_id": "TEXT",
            "camera_status": "TEXT DEFAULT 'Not connected'",
            "camera_last_updated": "TEXT"
        })

        add_missing_columns(cursor, "camera_events", {
            "camera_id": "TEXT",
            "distances_mm": "TEXT",
            "event_id": "TEXT",
            "direction": "TEXT",
            "quantity": "INTEGER NOT NULL DEFAULT 1",
            "confidence": "REAL"
        })

        # event_id must be unique, so INSERT OR IGNORE in routes/camera.py
        # can detect a duplicate camera event
        cursor.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS idx_camera_events_event_id
            ON camera_events (event_id)
        """)

        # Insert campus stops
        stops = [
            (
                "train_station",
                "Dundalk Train Station",
                "Demesne, Dundalk, Co. Louth, Ireland",
                None, None,
                "Dundalk railway station"
            ),
            (
                "main_reception",
                "DkIT Main Reception",
                "Dr. T.K. Whitaker Building, DkIT, Dundalk, Ireland",
                None, None,
                "Main campus reception"
            ),
            (
                "dkit_sport",
                "DkIT Sport",
                "Inner Relief Road, Dundalk, Co. Louth, Ireland",
                None, None,
                "DkIT Sport building"
            ),
            (
                "hoeys_lane",
                "Hoey's Lane Entrance",
                "Hoey's Lane Entrance, DkIT, Dundalk, Ireland",
                None, None,
                "Campus entrance"
            ),
            (
                "main_campus",
                "DkIT Main Campus",
                "Dundalk Institute of Technology, Dublin Road, Dundalk, Ireland",
                None, None,
                "Main campus"
            )
        ]

        cursor.executemany("""
            INSERT OR IGNORE INTO shuttle_stops (
                stop_id, stop_name, address,
                latitude, longitude, description
            )
            VALUES (?, ?, ?, ?, ?, ?)
        """, stops)

        # Insert the 21 timetable departures only once
        timetable = [
            ("08:25", "train_station", "main_campus",
             '["hoeys_lane", "dkit_sport"]',
             "Drop off at Hoey's Lane entrance and proceeds to DkIT Sport"),

            ("08:45", "dkit_sport", "main_campus", None, None),
            ("09:05", "dkit_sport", "main_campus", None, None),
            ("09:20", "dkit_sport", "main_campus", None, None),
            ("09:30", "main_reception", "dkit_sport", None, None),

            ("09:45", "dkit_sport", "train_station",
             '["hoeys_lane"]',
             "Drop off at Hoey's Lane entrance and proceeds to Dundalk Train Station"),

            ("10:00", "train_station", "main_campus", None, None),
            ("10:45", "dkit_sport", "main_campus", None, None),
            ("11:00", "main_reception", "dkit_sport", None, None),
            ("12:30", "main_reception", "dkit_sport", None, None),
            ("12:45", "dkit_sport", "main_campus", None, None),
            ("13:00", "main_reception", "dkit_sport", None, None),
            ("13:15", "dkit_sport", "main_campus", None, None),
            ("13:30", "main_reception", "dkit_sport", None, None),
            ("13:45", "dkit_sport", "main_campus", None, None),
            ("14:00", "main_reception", "dkit_sport", None, None),
            ("14:15", "dkit_sport", "main_campus", None, None),
            ("16:05", "main_reception", "dkit_sport", None, None),
            ("16:15", "dkit_sport", "main_campus", None, None),
            ("16:30", "main_reception", "train_station", None, None),
            ("17:10", "main_reception", "train_station",
             '["dkit_sport"]',
             "Via DkIT Sport")
        ]

        cursor.executemany("""
            INSERT INTO shuttle_timetable (
                departure_time,
                origin_stop_id,
                destination_stop_id,
                via_stop_ids,
                route_note
            )
            SELECT ?, ?, ?, ?, ?
            WHERE NOT EXISTS (
                SELECT 1
                FROM shuttle_timetable
                WHERE departure_time = ?
                  AND origin_stop_id = ?
                  AND destination_stop_id = ?
            )
        """, [
            (*row, row[0], row[1], row[2])
            for row in timetable
        ])

        # Correct any existing 09:45 record
        cursor.execute("""
            UPDATE shuttle_timetable
            SET destination_stop_id = 'train_station',
                via_stop_ids = '["hoeys_lane"]',
                route_note = ?
            WHERE departure_time = '09:45'
              AND origin_stop_id = 'dkit_sport'
        """, (
            "Drop off at Hoey's Lane entrance and proceeds to Dundalk Train Station",
        ))

        # Add default bus if it does not exist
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


def add_user(connection, username, password, role):
    """Create a user (or update the password and role of an existing one)."""
    from auth import hash_password

    connection.execute("""
        INSERT INTO users (username, password_hash, role, created_at)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(username) DO UPDATE SET
            password_hash = excluded.password_hash,
            role = excluded.role
    """, (username, hash_password(password), role,
          datetime.now(timezone.utc).isoformat()))


def ensure_default_users():
    """Create the first accounts from .env, only for usernames that do not exist.

    DRIVER_USERNAME / DRIVER_PASSWORD and PASSENGER_USERNAME / PASSENGER_PASSWORD.
    Passwords are hashed before they are saved and are never printed.
    To add more people later:  python create_user.py <username> <driver|passenger>
    """
    connection = get_connection()

    try:
        for role in ("driver", "passenger"):
            username = os.getenv(f"{role.upper()}_USERNAME", "").strip()
            password = os.getenv(f"{role.upper()}_PASSWORD", "")

            if not username:
                continue

            if len(password) < 10:
                print(f"{role} not created: {role.upper()}_PASSWORD must be "
                      "at least 10 characters")
                continue

            exists = connection.execute(
                "SELECT 1 FROM users WHERE username = ?", (username,)
            ).fetchone()

            if not exists:
                add_user(connection, username, password, role)
                print(f"{role.capitalize()} account '{username}' created.")

        connection.commit()

    finally:
        connection.close()
