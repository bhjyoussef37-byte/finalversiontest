#include <Servo.h>

Servo gateServo;

// Configuration
const int servoPin = 9;
const int closedAngle = 0;     // Angle when gate is closed
const int openAngle = 90;      // Angle when gate is open
const unsigned long openDuration = 12000; // Time to keep gate open in milliseconds (12 seconds)

unsigned long openTime = 0;
bool isGateOpen = false;

void setup() {
  Serial.begin(9600);
  gateServo.attach(servoPin);
  gateServo.write(closedAngle); // Initialize gate to closed position
}

void loop() {
  // Check for incoming serial commands
  if (Serial.available() > 0) {
    String command = Serial.readStringUntil('\n');
    command.trim(); // Remove any whitespace/newlines
    
    if (command == "OPEN") {
      openGate();
    }
  }

  // Check if it's time to close the gate
  if (isGateOpen && (millis() - openTime >= openDuration)) {
    closeGate();
  }
}

void openGate() {
  if (!isGateOpen) {
    gateServo.write(openAngle);
    isGateOpen = true;
    Serial.println("GATE_OPENED");
  }
  // Reset the timer even if it's already open, 
  // so consecutive "OPEN" commands extend the time.
  openTime = millis(); 
}

void closeGate() {
  if (isGateOpen) {
    gateServo.write(closedAngle);
    isGateOpen = false;
    Serial.println("GATE_CLOSED");
  }
}
