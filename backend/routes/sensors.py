
from fastapi import APIRouter, HTTPException
from datetime import datetime, timezone

from database import get_connection
from models import SensorReading

router = APIRouter(
    prefix="/api/sensors",
    tags=["Sensors"]
)


# POST receive sensor reading
@router.post("/readings")
def receive_sensor_reading(reading: SensorReading):

    connection = get_connection()
    cursor = connection.cursor()

    # Check if the bus exists
    cursor.execute(
        "SELECT bus_id FROM buses WHERE bus_id = ?",
        (reading.bus_id,)
    )

    bus = cursor.fetchone()

    if bus is None:
        connection.close()
        raise HTTPException(
            status_code=404,
            detail="Bus not found"
        )

    timestamp = datetime.now(timezone.utc).isoformat()

    # Save sensor reading
    cursor.execute("""
        INSERT INTO sensor_readings (
            bus_id,
            sensor_id,
            motion_detected,
            timestamp
        )
        VALUES (?, ?, ?, ?)
    """, (
        reading.bus_id,
        reading.sensor_id,
        reading.motion_detected,
        timestamp
    ))

    # Update sensor information in the buses table
    cursor.execute("""
        UPDATE buses
        SET sensor_id = ?,
            motion_detected = ?,
            sensor_status = ?,
            sensor_last_updated = ?
        WHERE bus_id = ?
    """, (
        reading.sensor_id,
        reading.motion_detected,
        "Healthy",
        timestamp,
        reading.bus_id
    ))

    connection.commit()
    connection.close()

    return {
        "message": "Sensor reading received successfully",
        "sensor_id": reading.sensor_id,
        "motion_detected": reading.motion_detected,
        "sensor_status": "Healthy"
    }


# GET sensor status
@router.get("/{bus_id}/status")
def get_sensor_status(bus_id: str):

    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute("""
        SELECT sensor_id,
               sensor_status,
               motion_detected,
               sensor_last_updated
        FROM buses
        WHERE bus_id = ?
    """, (bus_id,))

    bus = cursor.fetchone()
    connection.close()

    if bus is None:
        raise HTTPException(
            status_code=404,
            detail="Bus not found"
        )

    return {
        "bus_id": bus_id,
        "sensor_id": bus["sensor_id"] or "MOTION_01",
        "sensor_status": bus["sensor_status"] or "Not connected",
        "motion_detected": bool(bus["motion_detected"]),
        "last_updated": bus["sensor_last_updated"]
    }
