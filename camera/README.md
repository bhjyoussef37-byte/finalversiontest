# Smart Security ALPR System 🚗📷

An Automated License Plate Recognition (ALPR) system tailored for **Moroccan License Plates**. This project uses a two-stage YOLOv26 pipeline to first detect the license plate using Oriented Bounding Boxes (OBB), warp the perspective to flatten it, and then perform Optical Character Recognition (OCR) to read the Arabic characters and numbers.

It includes a built-in consensus algorithm to filter out false reads and a mock gate controller database for access management.

## Features ✨
* **Two-Stage YOLOv26 Pipeline**: 
  1. `best_plate_obb.pt`: Detects plates at any angle using OBB.
  2. `yolo26n_ocr_best_v2.pt`: Highly accurate OCR trained specifically on Moroccan plate characters (Arabic letters + numbers).
* **Multi-threaded Video Stream**: Ensures zero lag by offloading OpenCV camera reading to a background thread.
* **1D-NMS & Consensus Buffer**: Prevents duplicate character detections and requires multiple consecutive identical reads before granting/denying access to avoid false positives.
* **Arduino Hardware Integration**: Communicates via serial port to control a physical servo motor (barrier gate) when access is granted.
* **Smartphone Camera Support**: Stream directly from your phone using apps like DroidCam.

## Prerequisites 🛠️
You will need an NVIDIA GPU (e.g., RTX 3070, 4050) for real-time performance, though it can run on CPU at a lower frame rate.

* Python 3.8+
* PyTorch (with CUDA support)
* OpenCV (`opencv-python`)
* Ultralytics (`ultralytics`)
* PySerial (`pyserial`)
* (Optional) An Arduino board and a Servo motor for physical gate control.

## Installation 📥
1. Clone this repository to your local machine.
2. Ensure you have your Python environment activated (e.g., `env\Scripts\activate`).
3. Install the required dependencies:
   ```bash
   pip install ultralytics opencv-python torch torchvision torchaudio pyserial
   ```
4. Ensure the `models/` folder contains the necessary `.pt` weights:
   * `models/best_plate_obb.pt`
   * `models/yolo26n_ocr_best_v2.pt`

## Usage 🚀

### 1. Set up your Camera
This system is designed to use an IP Camera stream (like your smartphone). 
1. Install **DroidCam** on your iOS/Android device.
2. Ensure your phone and PC are on the same Wi-Fi network.
3. Open DroidCam and note the IP address and port (e.g., `10.200.39.152:4747`).

### 2. Configure the System
Open `main.py` and modify the `CONFIG` dictionary at the top of the file:
```python
CONFIG = {
    "camera_url": "http://YOUR_PHONE_IP:4747/video", # Update this with your DroidCam IP
    "model_obb": r"./models/best_plate_obb.pt",
    "model_ocr": r"./models/yolo26n_ocr_best_v2.pt",
    "target_fps": 10,
    "serial_port": "COM3", # Update with your Arduino's COM port
    
    # Add allowed plates here (Left_Numbers, Arabic_Letter, Right_Numbers)
    "allowed_plates": {
        ("37848", "ب", "40"), 
        ("45703", "ه", "6"), 
    }
}
```

### 3. Setup Hardware Gate (Optional)
If using the physical gate:
1. Connect a Servo motor to Pin 9 of your Arduino.
2. Upload the `arduino_code/gate_controller/gate_controller.ino` sketch to your Arduino board using the Arduino IDE.
3. Make sure the `serial_port` in `CONFIG` matches the port your Arduino is connected to.

### 4. Run the System
Execute the main script:
```bash
python main.py
```
* A window will pop up showing the live feed and the access status (🟢 GRANTED or 🔴 DENIED).
* Press `q` to safely shut down the system.

## Project Structure 📁
* `main.py`: The core ALPR engine, threading, and gate control logic.
* `ALPR_live.py`: Legacy/Alternative live script.
* `Scripts/`: Utility scripts for dataset processing, YOLO training (`training_CV.py`), dataset warping (`warp_ds.py`), and the Python-to-Arduino bridge (`serial_controller.py`).
* `arduino_code/`: Contains the Arduino sketch (`gate_controller.ino`) for physical gate operation.
* `models/`: Contains the YOLOv26 PyTorch weights.