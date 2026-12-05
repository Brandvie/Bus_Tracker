
from fastapi import APIRouter, Depends, HTTPException

from auth import require_user

from database import get_connection

router = APIRouter(
    prefix="/api/locations",
    tags=["Campus Locations"],
    dependencies=[Depends(require_user)]
)


# Get all shuttle stops
@router.get("/stops")
def get_stops():

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute("""
            SELECT *
            FROM shuttle_stops
            ORDER BY stop_name
        """)

        stops = [
            dict(row)
            for row in cursor.fetchall()
        ]

        return {
            "total_stops": len(stops),
            "stops": stops
        }

    finally:
        connection.close()


# Get one shuttle stop
@router.get("/stops/{stop_id}")
def get_stop(stop_id: str):

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute("""
            SELECT *
            FROM shuttle_stops
            WHERE stop_id = ?
        """, (stop_id,))

        stop = cursor.fetchone()

        if stop is None:
            raise HTTPException(
                status_code=404,
                detail="Stop not found"
            )

        return dict(stop)

    finally:
        connection.close()
