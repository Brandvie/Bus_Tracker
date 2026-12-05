
import logging

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from typing import Literal
from datetime import datetime, timezone

from auth import require_device_key, require_driver
from database import get_connection
from occupancy import (
    calculate_crowd_status,
    calculate_passenger_count
)

logger = logging.getLogger("camera")

router = APIRouter(
    prefix="/api/camera",
    tags=["Camera"]
)


class CameraEvent(BaseModel):
    event_id: str = Field(min_length=8, max_length=64,
                          pattern=r"^[A-Za-z0-9_-]+$")
    camera_id: str = Field(default="USB_CAM_01", min_length=1, max_length=32,
                           pattern=r"^[A-Za-z0-9_-]+$")
    direction: Literal["in", "out"]
    quantity: int = Field(default=1, ge=1, le=25)
    confidence: float | None = Field(default=None, ge=0, le=1)


# Only the camera (it knows the API key) can send events
@router.post("/event", dependencies=[Depends(require_device_key)])
def receive_camera_event(event: CameraEvent):

    connection = get_connection()
    cursor = connection.cursor()

    try:
        # Create camera event history table if it does not exist
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS camera_events (
                event_id TEXT PRIMARY KEY,
                bus_id TEXT NOT NULL,
                camera_id TEXT NOT NULL,
                direction TEXT NOT NULL,
                quantity INTEGER NOT NULL,
                confidence REAL,
                timestamp TEXT NOT NULL
            )
        """)

        bus_id = "DKIT_BUS_01"

        # Check that the bus exists
        cursor.execute(
            "SELECT * FROM buses WHERE bus_id = ?",
            (bus_id,)
        )

        bus = cursor.fetchone()

        if bus is None:
            raise HTTPException(
                status_code=404,
                detail="Bus not found"
            )

        # Prevent the same camera event being counted twice
        cursor.execute("""
            INSERT OR IGNORE INTO camera_events
            (event_id, bus_id, camera_id, direction,
             quantity, confidence, timestamp)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            event.event_id,
            bus_id,
            event.camera_id,
            event.direction,
            event.quantity,
            event.confidence,
            datetime.now(timezone.utc).isoformat()
        ))

        if cursor.rowcount == 0:
            connection.rollback()

            return {
                "message": "Camera event already processed",
                "duplicate": True,
                "current_passengers": bus["current_passengers"],
                "crowd_status": bus["crowd_status"]
            }

        # Calculate new passenger count
        new_count = calculate_passenger_count(
            bus["current_passengers"],
            event.direction,
            event.quantity,
            bus["capacity"]
        )

        # Calculate crowd status
        crowd_status = calculate_crowd_status(new_count, bus["capacity"])

        timestamp = datetime.now(timezone.utc).isoformat()

        # Update bus information
        cursor.execute("""
            UPDATE buses
            SET current_passengers = ?,
                crowd_status = ?,
                motion_detected = 1,
                camera_id = ?,
                camera_status = 'Connected',
                camera_last_updated = ?
            WHERE bus_id = ?
        """, (
            new_count,
            crowd_status,
            event.camera_id,
            timestamp,
            bus_id
        ))

        # Save occupancy history
        cursor.execute("""
            INSERT INTO occupancy
            (bus_id, current_passengers, crowd_status, timestamp)
            VALUES (?, ?, ?, ?)
        """, (
            bus_id,
            new_count,
            crowd_status,
            timestamp
        ))

        connection.commit()

        return {
            "message": "Camera event processed successfully",
            "duplicate": False,
            "event_id": event.event_id,
            "camera_id": event.camera_id,
            "direction": event.direction,
            "bus_id": bus_id,
            "current_passengers": new_count,
            "capacity": bus["capacity"],
            "crowd_status": crowd_status,
            "confidence": event.confidence,
            "timestamp": timestamp
        }

    except HTTPException:
        connection.rollback()
        raise

    except Exception:
        connection.rollback()
        # Log the real error on the server, but do not show it to the client
        logger.exception("Camera event failed")
        raise HTTPException(
            status_code=500,
            detail="Internal server error"
        )

    finally:
        connection.close()


# Event history is only for a signed-in driver
@router.get("/events/{bus_id}", dependencies=[Depends(require_driver)])
def get_camera_events(bus_id: str, limit: int = 20):

    if limit < 1 or limit > 100:
        raise HTTPException(
            status_code=400,
            detail="Limit must be between 1 and 100"
        )

    connection = get_connection()
    cursor = connection.cursor()

    try:
        cursor.execute("""
            SELECT *
            FROM camera_events
            WHERE bus_id = ?
            ORDER BY timestamp DESC
            LIMIT ?
        """, (bus_id, limit))

        events = [dict(row) for row in cursor.fetchall()]

        return {
            "bus_id": bus_id,
            "count": len(events),
            "events": events
        }

    finally:
        connection.close()
