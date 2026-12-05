
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query

from auth import require_device_key, require_driver, require_user
from database import get_connection
from models import MovementRequest, PassengerCountRequest
from occupancy import (
    add_camera_info,
    calculate_crowd_status,
    calculate_passenger_count
)

router = APIRouter(
    prefix="/api/occupancy",
    tags=["Occupancy"]
)


# Update passenger count and save the history
def update_bus_occupancy(bus_id, new_count, motion_detected):

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute(
            "SELECT capacity FROM buses WHERE bus_id = ?",
            (bus_id,)
        )

        bus = cursor.fetchone()

        if bus is None:
            raise HTTPException(
                status_code=404,
                detail="Bus not found"
            )

        capacity = bus["capacity"]

        # Keep count within the bus capacity
        new_count = max(0, min(new_count, capacity))

        crowd_status = calculate_crowd_status(new_count, capacity)

        timestamp = datetime.now(timezone.utc).isoformat()

        cursor.execute("""
            UPDATE buses
            SET current_passengers = ?,
                crowd_status = ?,
                motion_detected = ?
            WHERE bus_id = ?
        """, (
            new_count,
            crowd_status,
            motion_detected,
            bus_id
        ))

        cursor.execute("""
            INSERT INTO occupancy (
                bus_id,
                current_passengers,
                crowd_status,
                timestamp
            )
            VALUES (?, ?, ?, ?)
        """, (
            bus_id,
            new_count,
            crowd_status,
            timestamp
        ))

        connection.commit()

        return {
            "message": "Occupancy updated successfully",
            "bus_id": bus_id,
            "current_passengers": new_count,
            "capacity": capacity,
            "crowd_status": crowd_status,
            "motion_detected": motion_detected,
            "timestamp": timestamp
        }

    finally:
        connection.close()


# GET current bus occupancy (any signed-in user)
@router.get("/{bus_id}", dependencies=[Depends(require_user)])
def get_occupancy(bus_id: str):

    connection = get_connection()

    try:
        cursor = connection.cursor()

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

        return add_camera_info(bus)

    finally:
        connection.close()


# POST passengers entering or leaving (sent by the device, needs the API key)
@router.post("/{bus_id}/movement", dependencies=[Depends(require_device_key)])
def update_movement(
    bus_id: str,
    request: MovementRequest
):

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute("""
            SELECT current_passengers, capacity
            FROM buses
            WHERE bus_id = ?
        """, (bus_id,))

        bus = cursor.fetchone()

        if bus is None:
            raise HTTPException(
                status_code=404,
                detail="Bus not found"
            )

        current = bus["current_passengers"]
        capacity = bus["capacity"]

    finally:
        connection.close()

    new_count = calculate_passenger_count(
        current,
        request.direction,
        request.quantity,
        capacity
    )

    return update_bus_occupancy(
        bus_id,
        new_count,
        True
    )


# POST manual passenger count (driver only)
@router.post("/{bus_id}/count", dependencies=[Depends(require_driver)])
def update_count(
    bus_id: str,
    request: PassengerCountRequest
):

    return update_bus_occupancy(
        bus_id,
        request.current_passengers,
        False
    )


# POST reset passenger count (driver only)
@router.post("/{bus_id}/reset", dependencies=[Depends(require_driver)])
def reset_occupancy(bus_id: str):

    return update_bus_occupancy(
        bus_id,
        0,
        False
    )


# GET previous occupancy records (any signed-in user)
@router.get("/{bus_id}/history", dependencies=[Depends(require_user)])
def get_occupancy_history(
    bus_id: str,
    limit: int = Query(default=20, ge=1, le=100)
):

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute(
            "SELECT bus_id FROM buses WHERE bus_id = ?",
            (bus_id,)
        )

        bus = cursor.fetchone()

        if bus is None:
            raise HTTPException(
                status_code=404,
                detail="Bus not found"
            )

        cursor.execute("""
            SELECT id,
                   bus_id,
                   current_passengers,
                   crowd_status,
                   timestamp
            FROM occupancy
            WHERE bus_id = ?
            ORDER BY id DESC
            LIMIT ?
        """, (bus_id, limit))

        records = cursor.fetchall()

        return {
            "bus_id": bus_id,
            "total_returned": len(records),
            "history": [dict(record) for record in records]
        }

    finally:
        connection.close()
