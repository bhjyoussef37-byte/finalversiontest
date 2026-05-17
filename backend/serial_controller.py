import serial
import time

class GateSerialController:
    def __init__(self, port='COM3', baudrate=9600, timeout=1):
        self.port = port
        self.baudrate = baudrate
        self.timeout = timeout
        self.ser = None
        self.connected = False
        self.connect()

    def connect(self):
        try:
            self.ser = serial.Serial(self.port, self.baudrate, timeout=self.timeout)
            time.sleep(2)
            self.connected = True
            print(f"🔌 Connected to Arduino on {self.port}")
        except Exception as e:
            print(f"⚠️ Serial Connection Failed on {self.port}: {e}")
            self.connected = False

    def open_gate(self):
        if self.connected and self.ser:
            try:
                self.ser.write(b"OPEN\n")
                print("⚙️ Sent OPEN command to Gate")
            except Exception as e:
                print(f"⚠️ Failed to send command to gate: {e}")
                self.connect()
        else:
            print("⚠️ Cannot open gate: Arduino not connected. Retrying connection...")
            self.connect()
            if self.connected and self.ser:
                try:
                    self.ser.write(b"OPEN\n")
                    print("⚙️ Sent OPEN command to Gate after reconnect")
                except Exception:
                    pass

    def close(self):
        if self.ser and self.ser.is_open:
            self.ser.close()
            print("🔌 Serial connection closed safely")
            self.connected = False
