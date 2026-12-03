
from fastapi import APIRouter, HTTPException
from datetime import datetime, timezone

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


# Update bus occupancy and save history
def update_bus_occupancy(bus_id, new_count, motion_detected):

    connection = get_connection()
    cursor = connection.cursor()

    try:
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

        capacity = bus["capacity"]

        # Keep passenger count between 0 and bus capacity
        new_count = max(0, min(new_count, capacity))

        crowd_status = calculate_crowd_status(new_count)

        timestamp = datetime.now(timezone.utc).isoformat()

        # Update bus information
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

        # Save occupancy history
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
            "bus_id": bus_id,
            "current_passengers": new_count,
            "capacity": capacity,
            "crowd_status": crowd_status,
            "motion_detected": motion_detected
        }

    finally:
        connection.close()


# GET current occupancy
@router.get("/{bus_id}")
def get_occupancy(bus_id: str):

    connection = get_connection()
    cursor = connection.cursor()

    try:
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


# POST passenger movement
@router.post("/{bus_id}/movement")
def update_movement(
    bus_id: str,
    request: MovementRequest
):

    connection = get_connection()
    cursor = connection.cursor()

    try:
        cursor.execute(
            "SELECT current_passengers, capacity FROM buses WHERE bus_id = ?",
            (bus_id,)
        )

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
