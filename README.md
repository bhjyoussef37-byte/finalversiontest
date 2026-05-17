# 🚗 Smart Security ALPR — System Architecture & Documentation

Welcome to the **Smart Security Automatic License Plate Recognition (ALPR)** management system. This repository contains a production-ready, distributed parking security ecosystem. The system captures video frames via camera, performs high-precision deep learning object detection (OBB) and OCR (Optical Character Recognition) to extract license plates, and validates them against an SQLite database to actuate a physical gate via Arduino.

---

## 📐 1. System Architecture & Communication

The system is designed with a **decoupled microservices architecture** divided into four major layers:

```
                  +-----------------------------------+
                  |      Web Dashboard (Frontend)     |
                  |     HTML5 / Vanilla CSS / JS      |
                  +-----------------------------------+
                                    |
                         JSON HTTP Polling / POSTs
                                    v
+-----------------+       HTTP POST /api/verify      +-----------------------------------+
|  AI OCR Engine  | -------------------------------> |            Flask API              |
|  OpenCV / YOLO  |                                  |   Python 3 / SQLite3 / Serial     |
+-----------------+                                  +-----------------------------------+
                                                                      |
                                                                  USB Serial
                                                                 (OPEN\n, 9600)
                                                                      v
                                                     +-----------------------------------+
                                                     |        Arduino Gate Controller    |
                                                     |          gate_controller.ino      |
                                                     +-----------------------------------+
```

### Component Breakdown
1. **Frontend (Dashboard):** A pure HTML5/CSS3/Vanilla JS single-page web app styled with glassmorphism. It queries the backend API every 2 seconds for live statuses, logs, analytics, and parking states. It also features button triggers for direct manual gate control and database resets.
2. **Flask Backend:** Coordinates the entire system. It acts as the **exclusive owner of the Arduino USB serial connection** to prevent COM port conflicts, processes OCR plate verifications, manages plate database configurations, calculates complex aggregates for charts, and logs transactions.
3. **AI OCR Engine:** A standalone OpenCV video capture script. It feeds video frames through custom YOLO OBB (Oriented Bounding Boxes) and OCR models, groups reading segments to achieve a robust consensus, and makes a lightweight HTTP POST to the backend for verification.
4. **Arduino Controller:** Receives commands over USB serial to actuate a 5V/12V physical relay driving the gate barrier mechanism.

---

## 🗄️ 2. Database Schema

The system persists configurations, access history, and counter states inside an **SQLite** database file (`parking.db`).

### Table: `allowed_plates`
Stores registered vehicles authorized to enter the parking facility.
* **`id`** (`INTEGER`, Primary Key, Auto-increment)
* **`left_numbers`** (`TEXT`, Not Null) - *e.g., "14209"*
* **`arabic_letter`** (`TEXT`, Not Null) - *e.g., "ب"*
* **`right_numbers`** (`TEXT`, Not Null) - *e.g., "40"*
* **`owner_name`** (`TEXT`, Default '') - Name of vehicle owner.
* **`created_at`** (`TIMESTAMP`, Default `CURRENT_TIMESTAMP`)

### Table: `entry_logs`
Logs every single physical access attempt captured by the camera.
* **`id`** (`INTEGER`, Primary Key, Auto-increment)
* **`left_numbers`** (`TEXT`, Not Null)
* **`arabic_letter`** (`TEXT`, Not Null)
* **`right_numbers`** (`TEXT`, Not Null)
* **`status`** (`TEXT`, Not Null) - `GRANTED` or `DENIED`.
* **`confidence`** (`REAL`, Default 0.0) - Confidence percentage of the OCR detection.
* **`timestamp`** (`TIMESTAMP`, Default `CURRENT_TIMESTAMP`)

### Table: `parking_state`
A persistent singleton config table holding the live state of the parking space.
* **`id`** (`INTEGER`, Primary Key, Checked to be `1`)
* **`cars_in_parking`** (`INTEGER`, Default `0`)

---

## 🔌 3. Backend REST API Specifications

The backend serves JSON endpoints over port `5000`.

| Method | Endpoint | Description | Request Payload (JSON) / Query Params | Response Example (JSON) |
|:---|:---|:---|:---|:---|
| **POST** | `/api/verify` | Called by camera to verify plate, log attempt, open gate & increment parking counter if allowed | `{ "left": "14209", "letter": "ب", "right": "40", "confidence": 0.92 }` | `{ "allowed": true, "status": "GRANTED", "plate": "14209 \| ب \| 40" }` |
| **GET** | `/api/plates` | Retrieve all registered authorized vehicles | *None* | `[ { "id": 1, "left_numbers": "14209", "arabic_letter": "ب", "right_numbers": "40", "owner_name": "John Doe" } ]` |
| **POST** | `/api/plates` | Register a new authorized vehicle | `{ "left": "12345", "letter": "ه", "right": "6", "owner": "Alice" }` | `{ "message": "Plate added successfully" }` |
| **DELETE**| `/api/plates/<id>` | Delete an authorized vehicle by database ID | *None* | `{ "message": "Plate deleted successfully" }` |
| **GET** | `/api/logs` | Retrieve recent entry logs | `?limit=50` | `[ { "id": 12, "timestamp": "2026-05-17 14:15", "left_numbers": "14209", "arabic_letter": "ب", "right_numbers": "40", "confidence": 0.92, "status": "GRANTED" } ]` |
| **GET** | `/api/parking` | Retrieve the dynamic count of vehicles inside the lot | *None* | `{ "cars_in_parking": 3 }` |
| **POST** | `/api/parking/reset` | Resets the parking lot count back to 0 | *None* | `{ "message": "Parking count reset" }` |
| **POST** | `/api/gate/open` | Triggers a manual open command to the Arduino gate | *None* | `{ "message": "Gate opened" }` |
| **GET** | `/api/stats` | High-level statistics for dashboard layout | *None* | `{ "total_plates": 4, "total_entries": 124, "granted": 80, "denied": 44, "today_entries": 18 }` |
| **GET** | `/api/analytics`| Aggregate data for active Chart.js visual charts | `?days=7` | `{"hourly": [0,0,12,4,...], "daily_trend": [{"day":"2026-05-17", "count": 18}], ...}` |
| **GET** | `/api/exports/plates`| Download full list of registered vehicles as a native CSV file | *None* | *CSV download file* (UTF-8 BOM supported) |
| **GET** | `/api/exports/logs`  | Download entire access history database as a native CSV file | *None* | *CSV download file* (UTF-8 BOM supported) |

---

## 💿 4. Arduino Gate Controller

The physical gate barrier runs a simple, failsafe receiver program that communicates at a **9600 baud rate** on a configurable USB interface COM Port (defaults to `COM3` in Python).

### Arduino Hookup
* **Signal Pin:** Digital Pin `7` is wired to the Relay IN pin.
* **Actuation Duration:** Sets Pin 7 **HIGH** for 3 seconds (`3000ms`) to operate the gate barrier, then returns it **LOW** to close it.

---

## 🚀 5. How to Run the System

Follow these steps in order to start up the entire application successfully.

### Prerequisites
* Python 3.8+ installed on your system.
* Virtual environment (`env`) set up inside the `backend` directory with all requirements installed (`pip install -r requirements.txt`).
* PySerial module installed (`pip install pyserial`).

---

### Step 1: Upload the Arduino Sketch
1. Open Arduino IDE.
2. Load the sketch from `arduino_code/gate_controller/gate_controller.ino`.
3. Connect your Arduino board via USB and select the correct Board and Port (e.g. COM3).
4. Click **Upload**. Close Arduino IDE (to release the COM port!).

---

### Step 2: Start the Backend Server
1. Open a PowerShell terminal.
2. Navigate to the `backend` directory:
   ```powershell
   cd "C:\Users\bhjyo\Desktop\Smart-Security-main (2)\Smart-Security-main\backend"
   ```
3. Run the server using the virtual environment python interpreter:
   ```powershell
   .\env\Scripts\python.exe server.py
   ```
*The server will initialize `parking.db`, open the connection to your Arduino on `COM3`, and host the API server on `http://127.0.0.1:5000`.*

---

### Step 3: Run the AI Vision Engine
1. Open a second PowerShell terminal.
2. Navigate to the `camera` directory:
   ```powershell
   cd "C:\Users\bhjyo\Desktop\Smart-Security-main (2)\Smart-Security-main"
   ```
3. Execute the script with your desired camera source:
   * **PC Built-in Webcam:**
     ```powershell
     python camera/main.py --camera pc
     ```
   * **Remote IP Stream Camera:**
     ```powershell
     python camera/main.py --camera ip
     ```

---

### Step 4: Open the Web Dashboard
Since the Frontend is built using standard Vanilla JavaScript, there is no build or compilation step!

* **Option A (Easiest):** Open your file explorer, navigate to `frontend/`, and double-click `index.html`. It will open in your default browser.
* **Option B (HTTP server):** Run `python -m http.server 8000` inside the `frontend` folder, and navigate your browser to `http://localhost:8000`.

---

## 🛠️ 6. Troubleshooting

### 🔌 "Access Denied" or "COM Port busy"
* Make sure you have closed the Arduino IDE Serial Monitor before booting `server.py`. Only one program can use a COM Port at a time on Windows.
* Ensure you are not running two instances of `server.py` at the same time.

### 🌐 Frontend and Backend not connecting
* The frontend uses `http://127.0.0.1:5000` as its API target. Make sure your Flask backend starts up on `127.0.0.1` (which it does automatically).
* On Windows, avoid using `localhost` in browser endpoints if IPv6 conflicts are present; always navigate to explicit IPv4 loopbacks.
