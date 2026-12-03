
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Query

from database import get_connection
from models import MovementRequest, PassengerCountRequest
from occupancy import (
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

        crowd_status = calculate_crowd_status(new_count)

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


# GET current bus occupancy
@router.get("/{bus_id}")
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

        return dict(bus)

    finally:
        connection.close()


# POST passengers entering or leaving
@router.post("/{bus_id}/movement")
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


# POST manual passenger count
@router.post("/{bus_id}/count")
def update_count(
    bus_id: str,
    request: PassengerCountRequest
):

    return update_bus_occupancy(
        bus_id,
        request.current_passengers,
        False
    )


# POST reset passenger count
@router.post("/{bus_id}/reset")
def reset_occupancy(bus_id: str):

    return update_bus_occupancy(
        bus_id,
        0,
        False
    )


# GET previous occupancy records
@router.get("/{bus_id}/history")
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
