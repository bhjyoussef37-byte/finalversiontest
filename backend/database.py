"""
database.py — SQLite3 Database Layer for the Smart Security ALPR System.

This module handles all database interactions:
  - Creating the tables on first run
  - Pre-populating the allowed plates
  - Querying / Adding / Deleting plates
  - Logging every entry attempt
"""

import sqlite3
import os
import time

# Path to the database file (same folder as this script)
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "parking.db")


def _get_connection():
    """Creates and returns a new database connection with row_factory enabled."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row  # Allows accessing columns by name
    conn.execute("PRAGMA journal_mode=WAL")  # Better concurrent read performance
    return conn


def init_db():
    """Creates the tables if they don't exist and pre-populates default plates."""
    conn = _get_connection()
    cursor = conn.cursor()

    # --- Table 1: Authorized Plates ---
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS allowed_plates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            left_numbers TEXT NOT NULL,
            arabic_letter TEXT NOT NULL,
            right_numbers TEXT NOT NULL,
            owner_name TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(left_numbers, arabic_letter, right_numbers)
        )
    """)

    # --- Table 2: Entry Logs ---
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS entry_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            left_numbers TEXT NOT NULL,
            arabic_letter TEXT NOT NULL,
            right_numbers TEXT NOT NULL,
            status TEXT NOT NULL,
            confidence REAL DEFAULT 0.0,
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # --- Table 3: Parking State (single-row config table) ---
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS parking_state (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            cars_in_parking INTEGER DEFAULT 0
        )
    """)
    # Ensure the single row exists
    cursor.execute("INSERT OR IGNORE INTO parking_state (id, cars_in_parking) VALUES (1, 0)")

    # --- Pre-populate with existing hardcoded plates ---
    default_plates = [
        ("14209", "ب", "40", "Default Vehicle 1"),
        ("45703", "ه", "6", "Default Vehicle 2"),
        ("1111", "ج", "22", "Default Vehicle 3"),
    ]
    for left, letter, right, owner in default_plates:
        try:
            cursor.execute(
                "INSERT INTO allowed_plates (left_numbers, arabic_letter, right_numbers, owner_name) VALUES (?, ?, ?, ?)",
                (left, letter, right, owner)
            )
        except sqlite3.IntegrityError:
            pass  # Already exists, skip

    conn.commit()
    conn.close()
    print(f"[OK] Database initialized at: {DB_PATH}")


# ==============================================================================
# PLATE MANAGEMENT
# ==============================================================================

def get_all_plates():
    """Returns all authorized plates as a list of dictionaries."""
    conn = _get_connection()
    rows = conn.execute("SELECT * FROM allowed_plates ORDER BY created_at DESC").fetchall()
    conn.close()
    return [dict(row) for row in rows]


def add_plate(left_numbers, arabic_letter, right_numbers, owner_name=""):
    """Adds a new authorized plate. Returns True on success, False if duplicate."""
    conn = _get_connection()
    try:
        conn.execute(
            "INSERT INTO allowed_plates (left_numbers, arabic_letter, right_numbers, owner_name) VALUES (?, ?, ?, ?)",
            (left_numbers, arabic_letter, right_numbers, owner_name)
        )
        conn.commit()
        conn.close()
        return True
    except sqlite3.IntegrityError:
        conn.close()
        return False


def delete_plate(plate_id):
    """Deletes an authorized plate by its ID. Returns True if a row was deleted."""
    conn = _get_connection()
    cursor = conn.execute("DELETE FROM allowed_plates WHERE id = ?", (plate_id,))
    conn.commit()
    deleted = cursor.rowcount > 0
    conn.close()
    return deleted


def is_plate_allowed(left_numbers, arabic_letter, right_numbers):
    """Checks if a plate tuple exists in the authorized database."""
    conn = _get_connection()
    row = conn.execute(
        "SELECT id FROM allowed_plates WHERE left_numbers = ? AND arabic_letter = ? AND right_numbers = ?",
        (left_numbers, arabic_letter, right_numbers)
    ).fetchone()
    conn.close()
    return row is not None


# ==============================================================================
# ENTRY LOGGING
# ==============================================================================

def log_entry(left_numbers, arabic_letter, right_numbers, status, confidence=0.0):
    """Logs an entry attempt (GRANTED or DENIED) to the database."""
    conn = _get_connection()
    conn.execute(
        "INSERT INTO entry_logs (left_numbers, arabic_letter, right_numbers, status, confidence) VALUES (?, ?, ?, ?, ?)",
        (left_numbers, arabic_letter, right_numbers, status, confidence)
    )
    conn.commit()
    conn.close()


def get_logs(limit=50):
    """Returns the most recent entry logs."""
    conn = _get_connection()
    rows = conn.execute(
        "SELECT * FROM entry_logs ORDER BY timestamp DESC LIMIT ?", (limit,)
    ).fetchall()
    conn.close()
    return [dict(row) for row in rows]


def get_stats():
    """Returns summary statistics for the dashboard."""
    conn = _get_connection()
    total_plates = conn.execute("SELECT COUNT(*) FROM allowed_plates").fetchone()[0]
    total_entries = conn.execute("SELECT COUNT(*) FROM entry_logs").fetchone()[0]
    granted = conn.execute("SELECT COUNT(*) FROM entry_logs WHERE status = 'GRANTED'").fetchone()[0]
    denied = conn.execute("SELECT COUNT(*) FROM entry_logs WHERE status = 'DENIED'").fetchone()[0]

    # Today's entries
    today_entries = conn.execute(
        "SELECT COUNT(*) FROM entry_logs WHERE date(timestamp) = date('now')"
    ).fetchone()[0]

    conn.close()
    return {
        "total_plates": total_plates,
        "total_entries": total_entries,
        "granted": granted,
        "denied": denied,
        "today_entries": today_entries,
    }


# ==============================================================================
# ANALYTICS QUERIES
# ==============================================================================

def get_hourly_distribution():
    """Returns entry count grouped by hour of day (0-23) for traffic pattern analysis."""
    conn = _get_connection()
    rows = conn.execute("""
        SELECT CAST(strftime('%H', timestamp) AS INTEGER) as hour, COUNT(*) as count
        FROM entry_logs
        GROUP BY hour
        ORDER BY hour
    """).fetchall()
    conn.close()

    # Build a full 24-hour array (fill missing hours with 0)
    hourly = [0] * 24
    for row in rows:
        hourly[row["hour"]] = row["count"]
    return hourly


def get_daily_trend(days=7):
    """Returns entry count per day for the last N days."""
    conn = _get_connection()
    rows = conn.execute("""
        SELECT date(timestamp) as day, COUNT(*) as count
        FROM entry_logs
        WHERE timestamp >= datetime('now', ? || ' days')
        GROUP BY day
        ORDER BY day
    """, (f"-{days}",)).fetchall()
    conn.close()
    return [{"day": row["day"], "count": row["count"]} for row in rows]


def get_top_plates(limit=10):
    """Returns the most frequently detected plates."""
    conn = _get_connection()
    rows = conn.execute("""
        SELECT left_numbers, arabic_letter, right_numbers,
               COUNT(*) as total_count,
               SUM(CASE WHEN status = 'GRANTED' THEN 1 ELSE 0 END) as granted_count,
               SUM(CASE WHEN status = 'DENIED' THEN 1 ELSE 0 END) as denied_count,
               MAX(timestamp) as last_seen
        FROM entry_logs
        GROUP BY left_numbers, arabic_letter, right_numbers
        ORDER BY total_count DESC
        LIMIT ?
    """, (limit,)).fetchall()
    conn.close()
    return [dict(row) for row in rows]




def get_car_count():
    """Return the current number of cars inside the parking lot."""
    conn = _get_connection()
    count = conn.execute("SELECT cars_in_parking FROM parking_state WHERE id = 1").fetchone()[0]
    conn.close()
    return count

def increment_car_count():
    """Increment the car count by 1 and return the new total."""
    conn = _get_connection()
    conn.execute("UPDATE parking_state SET cars_in_parking = cars_in_parking + 1 WHERE id = 1")
    conn.commit()
    new_count = conn.execute("SELECT cars_in_parking FROM parking_state WHERE id = 1").fetchone()[0]
    conn.close()
    return new_count

def reset_car_count():
    """Reset the car count to zero."""
    conn = _get_connection()
    conn.execute("UPDATE parking_state SET cars_in_parking = 0 WHERE id = 1")
    conn.commit()
    conn.close()
    return 0

    """Returns the count of GRANTED vs DENIED entries."""
    conn = _get_connection()
    granted = conn.execute("SELECT COUNT(*) FROM entry_logs WHERE status = 'GRANTED'").fetchone()[0]
    denied = conn.execute("SELECT COUNT(*) FROM entry_logs WHERE status = 'DENIED'").fetchone()[0]
    conn.close()
    return {"granted": granted, "denied": denied}
