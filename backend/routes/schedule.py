
import json
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException

from auth import require_user
from database import get_connection

router = APIRouter(
    prefix="/api/schedule",
    tags=["Shuttle Schedule"],
    dependencies=[Depends(require_user)]
)


@router.get("/")
def get_timetable():
    connection = get_connection()

    try:
        rows = connection.execute("""
            SELECT
                t.*,
                origin.stop_name AS origin_name,
                origin.address AS origin_address,
                destination.stop_name AS destination_name,
                destination.address AS destination_address
            FROM shuttle_timetable t
            JOIN shuttle_stops origin
                ON t.origin_stop_id = origin.stop_id
            JOIN shuttle_stops destination
                ON t.destination_stop_id = destination.stop_id
            WHERE t.active = 1
            ORDER BY t.departure_time
        """).fetchall()

        departures = []

        for row in rows:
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


@router.get("/next")
def get_next_departure():
    connection = get_connection()

    try:
        rows = connection.execute("""
            SELECT *
            FROM shuttle_timetable
            WHERE active = 1
            ORDER BY departure_time
        """).fetchall()

        if not rows:
            return {"message": "No departures available"}

        current_time = datetime.now().strftime("%H:%M")

        next_departure = None
        next_day = False

        for row in rows:
            if row["departure_time"] >= current_time:
                next_departure = dict(row)
                break

        if next_departure is None:
            next_departure = dict(rows[0])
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
            "checked_at": current_time
        }

    finally:
        connection.close()


@router.get("/{departure_id}/route")
def get_departure_route(departure_id: int):
    connection = get_connection()

    try:
        departure = connection.execute("""
            SELECT *
            FROM shuttle_timetable
            WHERE id = ? AND active = 1
        """, (departure_id,)).fetchone()

        if departure is None:
            raise HTTPException(
                status_code=404,
                detail="Departure not found"
            )

        departure = dict(departure)

        if departure["via_stop_ids"]:
            via_stop_ids = json.loads(departure["via_stop_ids"])
        else:
            via_stop_ids = []

        # Build the ordered list of stops:
        # origin -> via stops -> destination
        ordered_stop_ids = [
            departure["origin_stop_id"]
        ]

        ordered_stop_ids.extend(via_stop_ids)

        ordered_stop_ids.append(
            departure["destination_stop_id"]
        )

        route_stops = []

        for stop_id in ordered_stop_ids:
            stop = connection.execute("""
                SELECT stop_id, stop_name, address,
                       latitude, longitude, description
                FROM shuttle_stops
                WHERE stop_id = ?
            """, (stop_id,)).fetchone()

            if stop is None:
                raise HTTPException(
                    status_code=404,
                    detail=f"Stop not found: {stop_id}"
                )

            route_stops.append(dict(stop))

        return {
            "departure_id": departure["id"],
            "departure_time": departure["departure_time"],
            "route_note": departure["route_note"],
            "total_stops": len(route_stops),
            "stops": route_stops
        }

    finally:
        connection.close()
