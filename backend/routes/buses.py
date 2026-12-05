from fastapi import APIRouter, Depends, HTTPException

from auth import require_driver, require_user
from database import get_connection
from models import CapacityRequest
from occupancy import add_camera_info, calculate_crowd_status
from datetime import datetime, timezone

# Everything here needs a signed-in user (driver or passenger)
router = APIRouter(
    prefix="/api/buses",
    tags=["Buses"],
    dependencies=[Depends(require_user)]
)


@router.get("/")
def get_buses():

    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute("SELECT * FROM buses")
    buses = cursor.fetchall()

    connection.close()

    return [add_camera_info(bus) for bus in buses]


@router.get("/{bus_id}")
def get_bus(bus_id: str):

    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute(
        "SELECT * FROM buses WHERE bus_id = ?",
        (bus_id,)
    )

    bus = cursor.fetchone()
    connection.close()

    if bus is None:
        raise HTTPException(
            status_code=404,
            detail="Bus not found"
        )

    return add_camera_info(bus)


# Driver only: change how many passengers the bus can carry (1 to 200)
@router.post("/{bus_id}/capacity", dependencies=[Depends(require_driver)])
def set_capacity(bus_id: str, request: CapacityRequest):

    connection = get_connection()

    try:
        cursor = connection.cursor()

        bus = cursor.execute(
            "SELECT current_passengers FROM buses WHERE bus_id = ?",
            (bus_id,)
        ).fetchone()

        if bus is None:
            raise HTTPException(
                status_code=404,
                detail="Bus not found"
            )

        # The count can never be higher than the new capacity
        count = min(bus["current_passengers"], request.capacity)
        status = calculate_crowd_status(count, request.capacity)

        cursor.execute("""
            UPDATE buses
            SET capacity = ?, current_passengers = ?, crowd_status = ?
            WHERE bus_id = ?
        """, (request.capacity, count, status, bus_id))

        cursor.execute("""
            INSERT INTO occupancy
            (bus_id, current_passengers, crowd_status, timestamp)
            VALUES (?, ?, ?, ?)
        """, (bus_id, count, status,
              datetime.now(timezone.utc).isoformat()))

        connection.commit()

        updated = cursor.execute(
            "SELECT * FROM buses WHERE bus_id = ?", (bus_id,)
        ).fetchone()

        return add_camera_info(updated)

    finally:
        connection.close()
