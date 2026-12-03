
from fastapi import APIRouter, HTTPException
from database import get_connection

router = APIRouter(
    prefix="/api/buses",
    tags=["Buses"]
)


@router.get("/")
def get_buses():

    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute("SELECT * FROM buses")
    buses = cursor.fetchall()

    connection.close()

    return [dict(bus) for bus in buses]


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

    return dict(bus)
