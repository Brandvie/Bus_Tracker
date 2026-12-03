
import json
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException

from database import get_connection
from models import SensorReading

router = APIRouter(
    prefix="/api/sensors",
    tags=["Sensors"]
)


@router.post("/readings")
def receive_sensor_reading(reading: SensorReading):

    if reading.distances_mm is not None:
        if len(reading.distances_mm) != 64:
            raise HTTPException(
                status_code=400,
                detail="The 8x8 sensor must provide exactly 64 distance values"
            )

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute(
            "SELECT bus_id FROM buses WHERE bus_id = ?",
            (reading.bus_id,)
        )

        bus = cursor.fetchone()

        if bus is None:
            raise HTTPException(
                status_code=404,
                detail="Bus not found"
            )

        timestamp = datetime.now(timezone.utc).isoformat()

        distances_json = (
            json.dumps(reading.distances_mm)
            if reading.distances_mm is not None
            else None
        )

        cursor.execute("""
            INSERT INTO sensor_readings (
                bus_id,
                sensor_id,
                motion_detected,
                timestamp,
                sensor_type,
                distances_mm
            )
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            reading.bus_id,
            reading.sensor_id,
            reading.motion_detected,
            timestamp,
            reading.sensor_type,
            distances_json
        ))

        cursor.execute("""
            UPDATE buses
            SET sensor_id = ?,
                sensor_type = ?,
                motion_detected = ?,
                sensor_status = ?,
                sensor_last_updated = ?
            WHERE bus_id = ?
        """, (
            reading.sensor_id,
            reading.sensor_type,
            reading.motion_detected,
            "Healthy",
            timestamp,
            reading.bus_id
        ))

        connection.commit()

        return {
            "message": "Sensor reading received successfully",
            "bus_id": reading.bus_id,
            "sensor_id": reading.sensor_id,
            "sensor_type": reading.sensor_type,
            "motion_detected": reading.motion_detected,
            "distance_values_received": (
                len(reading.distances_mm)
                if reading.distances_mm is not None
                else 0
            ),
            "sensor_status": "Healthy",
            "timestamp": timestamp
        }

    finally:
        connection.close()


@router.get("/{bus_id}/status")
def get_sensor_status(bus_id: str):

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute("""
            SELECT sensor_id,
                   sensor_type,
                   sensor_status,
                   motion_detected,
                   sensor_last_updated
            FROM buses
            WHERE bus_id = ?
        """, (bus_id,))

        bus = cursor.fetchone()

        if bus is None:
            raise HTTPException(
                status_code=404,
                detail="Bus not found"
            )

        return {
            "bus_id": bus_id,
            "sensor_id": bus["sensor_id"] or "TOF_8X8_01",
            "sensor_type": bus["sensor_type"] or "VL53L8CX_8X8_TOF",
            "sensor_status": bus["sensor_status"] or "Not connected",
            "motion_detected": bool(bus["motion_detected"]),
            "last_updated": bus["sensor_last_updated"]
        }

    finally:
        connection.close()


@router.get("/{bus_id}/latest")
def get_latest_sensor_reading(bus_id: str):

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute("""
            SELECT *
            FROM sensor_readings
            WHERE bus_id = ?
            ORDER BY id DESC
            LIMIT 1
        """, (bus_id,))

        reading = cursor.fetchone()

        if reading is None:
            raise HTTPException(
                status_code=404,
                detail="No sensor readings found"
            )

        result = dict(reading)

        if result["distances_mm"]:
            result["distances_mm"] = json.loads(
                result["distances_mm"]
            )

        return result

    finally:
        connection.close()
