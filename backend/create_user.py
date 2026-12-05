dir .env"""Add a user (or change a password):

    python create_user.py <username> <driver|passenger>

The password is typed here (it is not shown) and saved hashed.
"""
import getpass
import sys

from database import add_user, get_connection, initialize_database

if len(sys.argv) != 3 or sys.argv[2] not in ("driver", "passenger"):
    raise SystemExit("Usage: python create_user.py <username> <driver|passenger>")

username, role = sys.argv[1], sys.argv[2]
password = getpass.getpass("Password (at least 10 characters): ")

if len(password) < 10:
    raise SystemExit("Password is too short.")

if password != getpass.getpass("Repeat password: "):
    raise SystemExit("Passwords do not match.")

initialize_database()
connection = get_connection()
add_user(connection, username, password, role)
connection.commit()
connection.close()
print(f"{role.capitalize()} '{username}' saved.")
