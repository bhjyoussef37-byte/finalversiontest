import os
import cv2
import argparse
import time
import torch
import numpy as np
import collections
import re
import threading
import requests
from ultralytics import YOLO

# ==============================================================================
# 1. GLOBAL CONFIGURATION
# ==============================================================================
API_URL = "http://localhost:5000/api"
CONFIG = {
    "camera_url": "http://10.19.201.216:4747/video",
    "model_obb": r"./models/best_plate_obb.pt",
    "model_ocr": r"./models/yolo26n_ocr_best_v2.pt",
    "target_fps": 10,
    "max_buffer_size": 8,
    "cooldown_sec": 30,
    "serial_port": "COM4",
    
    # DATABASE FORMAT: Stored as Tuples (Left_Numbers, Arabic_Letter, Right_Numbers)
    "allowed_plates": {
        ("14209", "ب", "40"), 
        ("45703", "ه", "6"), 
        ("1111", "ج", "22")
    }
}

ARABIC_DICTIONARY = {
    '10': 'أ', '11': 'ب', '12': 'و', '13': 'د', '14': 'ه', 
    '15': 'ج', '16': 'ز', '17': 'ط', '18': 'ي', '19': 'ك', '20': 'ل'
}

YOLO_CLASSES = ['0', '1', '10', '11', '12', '13', '14', '15', '16', '17', '18', '19', '2', '20', '3', '4', '5', '6', '7', '8', '9']

# ==============================================================================
# 2. VIDEO STREAM MODULE (ANTI-LAG THREADING)
# ==============================================================================
class VideoReader:
    """Runs the IP camera stream in a separate background thread to clear network buffers."""
    def __init__(self, src):
        self.stream = cv2.VideoCapture(src)
        self.stream.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        self.grabbed, self.frame = self.stream.read()
        self.stopped = False

    def start(self):
        threading.Thread(target=self.update, daemon=True).start()
        return self

    def update(self):
        while not self.stopped:
            if not self.grabbed:
                self.stop()
            else:
                self.grabbed, self.frame = self.stream.read()

    def read(self):
        return self.grabbed, self.frame

    def stop(self):
        self.stopped = True
        self.stream.release()

# ==============================================================================
# 3. GATE LOGIC & SECURITY MODULE (CONSENSUS)
# ==============================================================================
class GateController:
    """Manages the memory buffer, consensus math, cooldowns, and hardware triggers."""
    def __init__(self, config):
        self.buffer = collections.deque(maxlen=config["max_buffer_size"])
        self.allowed_plates = config["allowed_plates"]  # Fallback if server is offline
        self.cooldown = config["cooldown_sec"]
        self.locked_plate = None
        self.last_log_time = 0
        self.current_status = "WAITING..."
        
        # UI Mapping: Translates Arabic to Latin ONLY for the OpenCV display to avoid rendering bugs
        self.ui_map = {
            'أ': 'A', 'ب': 'B', 'و': 'W', 'د': 'D', 'ه': 'H', 
            'ج': 'J', 'ز': 'Z', 'ط': 'T', 'ي': 'Y', 'ك': 'K', 'ل': 'L'
        }

    def _check_plate_api(self, plate_tuple, confidence):
        """Calls the Flask backend API to verify the plate. Falls back to hardcoded set on failure."""
        left, letter, right = plate_tuple
        try:
            resp = requests.post(f"{API_URL}/verify", json={
                "left": left, "letter": letter, "right": right, "confidence": confidence
            }, timeout=2)
            data = resp.json()
            return data.get("allowed", False)
        except Exception as e:
            print(f"⚠️ [API] Server unreachable ({e}). Falling back to local list.")
            return plate_tuple in self.allowed_plates

    def _log_action(self, plate_tuple, status, confidence):
        current_time = time.strftime("%H:%M:%S")
        left, letter, right = plate_tuple
        print(f"💾 [DB] {current_time} | Plate: {left} | {letter} | {right:<3} | Conf: {confidence*100:.0f}% | {status}")

    def process_reading(self, plate_tuple, confidence):
        """Receives a valid reading, adds to buffer, and evaluates consensus."""
        self.buffer.append({"plate": plate_tuple, "conf": confidence})
        
        # 1. Count occurrences in the buffer
        counter = {}
        for reading in self.buffer:
            txt = reading["plate"]
            if txt not in counter:
                counter[txt] = {"count": 0, "sum_conf": 0.0}
            counter[txt]["count"] += 1
            counter[txt]["sum_conf"] += reading["conf"]

        # 2. Find the dominant reading
        best_plate = max(counter.keys(), key=lambda k: counter[k]["count"])
        best_count = counter[best_plate]["count"]
        avg_conf = counter[best_plate]["sum_conf"] / best_count

        # 3. Smart Guessing Thresholds
        required_reads = 2 if avg_conf >= 0.85 else (3 if avg_conf >= 0.70 else (5 if avg_conf >= 0.50 else 7))

        # 4. Decision Making
        if best_count >= required_reads:
            time_elapsed = time.time() - self.last_log_time
            
            # Check Cooldown
            if best_plate != self.locked_plate or time_elapsed > self.cooldown:
                self.locked_plate = best_plate
                self.last_log_time = time.time()
                
                # Format for UI (Using Latin letter to prevent OpenCV scrambling)
                ui_letter = self.ui_map.get(best_plate[1], "?")
                ui_string = f"{best_plate[0]} - {ui_letter} - {best_plate[2]}"
                
                # Database Check (via API → SQLite, with local fallback)
                if self._check_plate_api(best_plate, avg_conf):
                    self._log_action(best_plate, "🟢 ACCESS GRANTED", avg_conf)
                    self.current_status = f"GRANTED: {ui_string}"
                    # Gate is automatically opened by the backend server API upon successful verification
                else:
                    self._log_action(best_plate, "🔴 ACCESS DENIED", avg_conf)
                    self.current_status = f"DENIED: {ui_string}"
            
            self.buffer.clear()
            
        elif len(self.buffer) == self.buffer.maxlen:
            print(f"⏳ [INFO] Conflicting reads. Dropping buffer to prevent errors.")
            self.buffer.clear()

        return self.current_status

# ==============================================================================
# 4. ALPR VISION ENGINE (YOLO & MATH)
# ==============================================================================
class ALPREngine:
    """Orchestrates the YOLO models, perspective warping, and 1D-NMS."""
    def __init__(self, config):
        os.environ["CUDA_VISIBLE_DEVICES"] = "0"
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        print(f"🚀 Booting ALPR System on: {self.device.upper()}")
        
        self.model_plate = YOLO(config["model_obb"]).to(self.device)
        self.model_ocr = YOLO(config["model_ocr"]).to(self.device)
        self.gate = GateController(config)
        self.frame_delay = 1.0 / config["target_fps"]

    @staticmethod
    def _order_points(pts):
        rect = np.zeros((4, 2), dtype="float32")
        s = pts.sum(axis=1)
        diff = np.diff(pts, axis=1)
        rect[0], rect[2] = pts[np.argmin(s)], pts[np.argmax(s)]
        rect[1], rect[3] = pts[np.argmin(diff)], pts[np.argmax(diff)]
        return rect

    @staticmethod
    def _smart_reconstruction(raw_chars):
        if len(raw_chars) < 3: 
            return ("", "", ""), 0, False
        
        raw_chars.sort(key=lambda x: x[0])
        clean_chars = []
        
        # 1D-NMS: Merge overlapping bounding boxes
        for c in raw_chars:
            if not clean_chars:
                clean_chars.append(c)
            else:
                prev = clean_chars[-1]
                if abs(c[0] - prev[0]) < ((c[3] + prev[3]) / 2 * 0.4):
                    if c[2] > prev[2]: 
                        clean_chars[-1] = c
                else:
                    clean_chars.append(c)

        # Morphological Fix: A Moroccan plate has exactly 1 letter. Drop hallucinations.
        found_letters = [c for c in clean_chars if c[1] in ARABIC_DICTIONARY.values()]
        if len(found_letters) > 1:
            best_letter = max(found_letters, key=lambda i: i[2])
            clean_chars = [c for c in clean_chars if c not in found_letters or c == best_letter]

        raw_string = "".join([c[1] for c in clean_chars])
        avg_conf = float(np.mean([c[2] for c in clean_chars]))
        
        # Strict Regex Validation
        pattern = rf"^\d{{1,5}}[{"".join(ARABIC_DICTIONARY.values())}]\d{{1,2}}$"
        is_valid = bool(re.match(pattern, raw_string))
        
        plate_tuple = ("", "", "")
        
        # Tuple Slicing
        if is_valid and len(found_letters) > 0:
            target_letter = found_letters[0][1] if len(found_letters) == 1 else best_letter[1]
            letter_index = [c[1] for c in clean_chars].index(target_letter)
            
            left_part = "".join([c[1] for c in clean_chars[:letter_index]])
            right_part = "".join([c[1] for c in clean_chars[letter_index+1:]])
            plate_tuple = (left_part, target_letter, right_part)

        return plate_tuple, avg_conf, is_valid

    def run(self, camera_url):
        print("📡 Connecting to video stream...")
        stream = VideoReader(camera_url).start()
        time.sleep(1)
        
        last_analysis_time = time.time()
        ui_status = "WAITING..."

        try:
            while True:
                ret, frame = stream.read()
                if not ret or frame is None:
                    time.sleep(0.05)
                    continue

                # Target FPS Regulator
                current_time = time.time()
                if current_time - last_analysis_time < self.frame_delay:
                    cv2.imshow("ALPR Live Feed", cv2.resize(frame, (800, 600)))
                    if cv2.waitKey(1) & 0xFF == ord('q'): break
                    continue
                last_analysis_time = current_time

                # --- PHASE 1: PLATE DETECTION ---
                small = cv2.resize(frame, (640, 480))
                res_plate = self.model_plate.predict(small, conf=0.5, verbose=False)

                if res_plate[0].obb is not None and len(res_plate[0].obb) > 0:
                    for obb in res_plate[0].obb:
                        if int(obb.cls[0]) != 0: continue

                        # Extraction & Math
                        pts = obb.xyxyxyxy[0].cpu().numpy()
                        pts[:, 0] *= frame.shape[1] / 640
                        pts[:, 1] *= frame.shape[0] / 480
                        cv2.polylines(frame, [pts.astype(np.int32)], isClosed=True, color=(0, 255, 0), thickness=3)

                        rect = self._order_points(pts)
                        mw = max(int(np.linalg.norm(rect[2] - rect[3])), int(np.linalg.norm(rect[1] - rect[0])))
                        mh = max(int(np.linalg.norm(rect[1] - rect[2])), int(np.linalg.norm(rect[0] - rect[3])))
                        
                        dst = np.array([[0, 0], [mw - 1, 0], [mw - 1, mh - 1], [0, mh - 1]], dtype="float32")
                        crop = cv2.warpPerspective(frame, cv2.getPerspectiveTransform(rect, dst), (mw, mh))
                        if crop.size == 0: continue
                        
                        cv2.imshow("Warped Plate", crop)

                        # --- PHASE 2: OCR ---
                        res_ocr = self.model_ocr.predict(crop, conf=0.35, iou=0.5, verbose=False)
                        raw_chars = []
                        for box in res_ocr[0].boxes:
                            x1, y1, x2, y2 = box.xyxy[0].cpu().numpy()
                            name = YOLO_CLASSES[int(box.cls[0])]
                            raw_chars.append(((x1+x2)/2, ARABIC_DICTIONARY.get(name, name), float(box.conf[0]), abs(x2-x1)))

                        # --- PHASE 3: BUSINESS LOGIC ---
                        plate_tuple, conf, is_valid = self._smart_reconstruction(raw_chars)
                        if is_valid:
                            ui_status = self.gate.process_reading(plate_tuple, conf)

                # --- UI DISPLAY ---
                color = (0, 255, 0) if "GRANTED" in ui_status else ((0, 0, 255) if "DENIED" in ui_status else (0, 255, 255))
                cv2.putText(frame, ui_status, (10, 40), cv2.FONT_HERSHEY_SIMPLEX, 1, color, 2)
                cv2.imshow("ALPR Live Feed", cv2.resize(frame, (800, 600)))
                
                if cv2.waitKey(1) & 0xFF == ord('q'): break
        finally:
            print("🛑 Shutting down system safely...")
            stream.stop()
            if hasattr(self, 'gate') and hasattr(self.gate, 'serial_ctrl'):
                self.gate.serial_ctrl.close()
            cv2.destroyAllWindows()

# ==============================================================================
# SYSTEM BOOTSTRAP
# ==============================================================================
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="ALPR System Camera Input Selection")
    parser.add_argument("--camera", type=str, choices=["pc", "ip"], default="ip", help="Select 'pc' for local webcam (0) or 'ip' for remote camera URL")
    args = parser.parse_args()

    camera_source = 0 if args.camera == "pc" else CONFIG["camera_url"]

    system = ALPREngine(CONFIG)
    system.run(camera_source)