"""
server.py — Flask API Server for the Smart Security ALPR System.

Runs on port 5000 and provides REST endpoints for:
  - Plate verification (called by main.py's GateController)
  - Plate management (add/delete authorized plates)
  - Entry log retrieval
  - System status & statistics
"""

from flask import Flask, request, jsonify, make_response
from flask_cors import CORS
import database
import time
import csv
from serial_controller import GateSerialController

# Global gate controller – owns the Arduino serial port
gate_controller = GateSerialController(port='COM3')  # adjust if needed

app = Flask(__name__)
CORS(app)  # Allow the frontend to make requests from any origin

# In-memory status for the live dashboard (updated by the camera module)
system_status = {
    "status": "WAITING...",
    "last_plate": "",
    "last_update": "",
    "camera_active": False,
}


# ==============================================================================
# PLATE VERIFICATION (Called by camera/main.py)
# ==============================================================================

@app.route("/api/verify", methods=["POST"])
def verify_plate():
    """
    Receives a plate tuple from the camera module and checks the database.
    Also logs the entry attempt.
    Expected JSON: { "left": "14209", "letter": "ب", "right": "40", "confidence": 0.92 }
    """
    data = request.get_json()
    if not data:
        return jsonify({"error": "No JSON body provided"}), 400

    left = data.get("left", "")
    letter = data.get("letter", "")
    right = data.get("right", "")
    confidence = data.get("confidence", 0.0)

    is_allowed = database.is_plate_allowed(left, letter, right)
    status = "GRANTED" if is_allowed else "DENIED"

    # Log the entry attempt
    database.log_entry(left, letter, right, status, confidence)

    # Update live status for the dashboard
    system_status["status"] = status
    system_status["last_plate"] = f"{left} | {letter} | {right}"
    system_status["last_update"] = time.strftime("%Y-%m-%d %H:%M:%S")
    system_status["camera_active"] = True

    # If access is granted, open the gate and increment parking count
    if is_allowed:
        gate_controller.open_gate()
        database.increment_car_count()
    
    return jsonify({
        "allowed": is_allowed,
        "status": status,
        "plate": f"{left} | {letter} | {right}"
    })


# ==============================================================================
# PLATE MANAGEMENT
# ==============================================================================

@app.route("/api/plates", methods=["GET"])
def get_plates():
    """Returns all authorized plates."""
    plates = database.get_all_plates()
    return jsonify(plates)


@app.route("/api/plates", methods=["POST"])
def add_plate():
    """
    Adds a new authorized plate.
    Expected JSON: { "left": "12345", "letter": "ب", "right": "10", "owner": "John" }
    """
    data = request.get_json()
    if not data:
        return jsonify({"error": "No JSON body provided"}), 400

    left = data.get("left", "")
    letter = data.get("letter", "")
    right = data.get("right", "")
    owner = data.get("owner", "")

    if not left or not letter or not right:
        return jsonify({"error": "Missing required fields: left, letter, right"}), 400

    success = database.add_plate(left, letter, right, owner)
    if success:
        return jsonify({"message": "Plate added successfully"}), 201
    else:
        return jsonify({"error": "Plate already exists"}), 409


@app.route("/api/plates/<int:plate_id>", methods=["DELETE"])
def remove_plate(plate_id):
    """Deletes an authorized plate by ID."""
    success = database.delete_plate(plate_id)
    if success:
        return jsonify({"message": "Plate deleted successfully"})
    else:
        return jsonify({"error": "Plate not found"}), 404


# ==============================================================================
# ENTRY LOGS
# ==============================================================================

@app.route("/api/logs", methods=["GET"])
def get_logs():
    """Returns the most recent entry logs. Optional query: ?limit=50"""
    limit = request.args.get("limit", 50, type=int)
    logs = database.get_logs(limit)
    return jsonify(logs)


# ==============================================================================
# SYSTEM STATUS & STATS
# ==============================================================================

@app.route("/api/status", methods=["GET"])
def get_status():
    """Returns the current live system status (for dashboard polling)."""
    return jsonify(system_status)


@app.route("/api/stats", methods=["GET"])
def get_stats():
    """Returns summary statistics for the dashboard cards."""
    stats = database.get_stats()
    return jsonify(stats)


# ==============================================================================
# EXPORTS (CSV & Excel with UTF-8 BOM for Arabic characters support)
# ==============================================================================

@app.route("/api/exports/plates", methods=["GET"])
def export_plates():
    """Generates and downloads a CSV of all authorized plates with UTF-8 BOM."""
    plates = database.get_all_plates()
    
    si = io.StringIO()
    cw = csv.writer(si)
    
    # Write headers
    cw.writerow(["ID", "Left Numbers", "Arabic Letter", "Right Numbers", "Owner Name", "Created At"])
    
    # Write rows
    for p in plates:
        cw.writerow([
            p.get("id"),
            p.get("left_numbers"),
            p.get("arabic_letter"),
            p.get("right_numbers"),
            p.get("owner_name"),
            p.get("created_at")
        ])
    
    response = make_response("\ufeff" + si.getvalue())
    response.headers["Content-Disposition"] = "attachment; filename=authorized_plates.csv"
    response.headers["Content-type"] = "text/csv; charset=utf-8"
    return response


@app.route("/api/exports/logs", methods=["GET"])
def export_logs():
    """Generates and downloads a CSV of all entry logs (unlimited) with UTF-8 BOM."""
    logs = database.get_logs(limit=100000)
    
    si = io.StringIO()
    cw = csv.writer(si)
    
    # Write headers
    cw.writerow(["ID", "Timestamp", "Left Numbers", "Arabic Letter", "Right Numbers", "Confidence", "Status"])
    
    # Write rows
    for l in logs:
        confidence_str = f"{l.get('confidence', 0.0)*100:.0f}%" if l.get('confidence') is not None else "0%"
        cw.writerow([
            l.get("id"),
            l.get("timestamp"),
            l.get("left_numbers"),
            l.get("arabic_letter"),
            l.get("right_numbers"),
            confidence_str,
            l.get("status")
        ])
    
    response = make_response("\ufeff" + si.getvalue())
    response.headers["Content-Disposition"] = "attachment; filename=entry_logs.csv"
    response.headers["Content-type"] = "text/csv; charset=utf-8"
    return response


# ==============================================================================
# PARKING STATE ENDPOINTS
# ==============================================================================

@app.route("/api/parking", methods=["GET"])
def get_parking_state():
    """Return the current number of cars inside the parking lot."""
    count = database.get_car_count()
    return jsonify({"cars_in_parking": count})

@app.route("/api/parking/reset", methods=["POST"])
def reset_parking_state():
    """Reset the car count to zero (admin only)."""
    database.reset_car_count()
    return jsonify({"message": "Parking count reset"})

@app.route("/api/gate/open", methods=["POST"])
def manual_gate_open():
    """Manually trigger the gate via the backend (frontend button)."""
    gate_controller.open_gate()
    return jsonify({"message": "Gate opened"})

# ==============================================================================
# ANALYTICS
# ==============================================================================



# ==============================================================================
# SERVER BOOTSTRAP
# ==============================================================================

if __name__ == "__main__":
    print("=" * 60)
    print("   [START] Smart Security ALPR - Backend Server")
    print("=" * 60)
    database.init_db()
    print("[INFO] Server starting on http://localhost:5000")
    print("=" * 60)
    app.run(host="0.0.0.0", port=5000, debug=True)