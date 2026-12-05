
# Crowd level as a percentage of capacity, the same rule the web pages use
# (see docs/frontend-api-contract.md):
#   0 - 49% full  -> Quiet
#   50 - 99% full -> Busy
#   100%          -> Full
def calculate_crowd_status(passengers, capacity=25):
    if capacity <= 0:
        return "Quiet"

    if passengers >= capacity:
        return "Full"

    if passengers * 100 / capacity >= 50:
        return "Busy"

    return "Quiet"


def calculate_passenger_count(current, direction, quantity, capacity=25):
    if direction == "in":
        new_count = current + quantity
    elif direction == "out":
        new_count = current - quantity
    else:
        new_count = current

    new_count = max(0, new_count)
    new_count = min(capacity, new_count)

    return new_count


# ---- Camera "alive" information, worked out when the bus is read ----
# motion_detected   = a person was counted in the last MOTION_SECONDS seconds
# camera_status     = Connected / No signal / Not connected
MOTION_SECONDS = 10
CAMERA_ONLINE_SECONDS = 30


def add_camera_info(bus, now=None):
    """Take a bus (dict) and fix motion_detected and camera_status from the
    time of the last camera event. Returns a new dict."""
    from datetime import datetime, timezone

    bus = dict(bus)
    now = now or datetime.now(timezone.utc)

    last = bus.get("camera_last_updated")
    age = None

    if last:
        try:
            age = (now - datetime.fromisoformat(last)).total_seconds()
        except ValueError:
            age = None

    bus["motion_detected"] = 1 if age is not None and age <= MOTION_SECONDS else 0

    if age is None:
        bus["camera_status"] = "Not connected"
    elif age <= CAMERA_ONLINE_SECONDS:
        bus["camera_status"] = "Connected"
    else:
        bus["camera_status"] = "No signal"

    return bus
