
import json
from datetime import datetime

from fastapi import APIRouter, HTTPException

from database import get_connection

router = APIRouter(
    prefix="/api/schedule",
    tags=["Shuttle Schedule"]
)


# Get the complete shuttle timetable
@router.get("/")
def get_timetable():

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute("""
            SELECT
                t.id,
                t.departure_time,
                t.origin_stop_id,
                origin.stop_name AS origin_name,
                t.destination_stop_id,
                destination.stop_name AS destination_name,
                t.via_stop_ids,
                t.route_note,
                t.active
            FROM shuttle_timetable t
            JOIN shuttle_stops origin
                ON t.origin_stop_id = origin.stop_id
            JOIN shuttle_stops destination
                ON t.destination_stop_id = destination.stop_id
            WHERE t.active = 1
            ORDER BY t.departure_time
        """)

        departures = []

        for row in cursor.fetchall():
            departure = dict(row)

            if departure["via_stop_ids"]:
                departure["via_stop_ids"] = json.loads(
                    departure["via_stop_ids"]
                )
            else:
                departure["via_stop_ids"] = []

            departures.append(departure)

        return {
            "total_departures": len(departures),
            "departures": departures
        }

    finally:
        connection.close()


# Get the next scheduled shuttle departure
@router.get("/next")
def get_next_departure():

    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute("""
            SELECT
                t.id,
                t.departure_time,
                t.origin_stop_id,
                origin.stop_name AS origin_name,
                t.destination_stop_id,
                destination.stop_name AS destination_name,
                t.via_stop_ids,
                t.route_note
            FROM shuttle_timetable t
            JOIN shuttle_stops origin
                ON t.origin_stop_id = origin.stop_id
            JOIN shuttle_stops destination
                ON t.destination_stop_id = destination.stop_id
            WHERE t.active = 1
            ORDER BY t.departure_time
        """)

        departures = [dict(row) for row in cursor.fetchall()]

        if not departures:
            raise HTTPException(
                status_code=404,
                detail="No shuttle departures found"
            )

        current_time = datetime.now().strftime("%H:%M")

        next_departure = next(
            (
                departure for departure in departures
                if departure["departure_time"] >= current_time
            ),
            None
        )

        next_day = False

        if next_departure is None:
            next_departure = departures[0]
            next_day = True

        if next_departure["via_stop_ids"]:
            next_departure["via_stop_ids"] = json.loads(
                next_departure["via_stop_ids"]
            )
        else:
            next_departure["via_stop_ids"] = []

        return {
            "next_departure": next_departure,
            "next_day": next_day,
            "checked_at": datetime.now().isoformat()
        }

    finally:
        connection.close()
