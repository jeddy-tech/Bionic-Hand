#include <Wire.h>
#include <Adafruit_PWMServoDriver.h>

Adafruit_PWMServoDriver pwm = Adafruit_PWMServoDriver(0x40);

const byte FINGER_COUNT = 5;

// PCA9685 channels: thumb, pointer, middle, ring, pinky.
const byte SERVO_CHANNELS[FINGER_COUNT] = {0, 1, 2, 3, 4};

// Direct PCA9685 pulse values for each finger.
// Swap a finger's OPEN_PULSE and CLOSED_PULSE values if it moves backward.
const int OPEN_PULSE[FINGER_COUNT] = {250, 250, 250, 250, 250};
const int CLOSED_PULSE[FINGER_COUNT] = {450, 450, 450, 450, 450};

char commandBuffer[7];
byte commandIndex = 0;


void applyCommand() {
  // A valid command is exactly H followed by five 0/1 states.
  if (commandBuffer[0] != 'H') {
    return;
  }

  for (byte i = 0; i < FINGER_COUNT; i++) {
    char state = commandBuffer[i + 1];
    if (state != '0' && state != '1') {
      return;
    }
  }

  for (byte i = 0; i < FINGER_COUNT; i++) {
    int pulse = commandBuffer[i + 1] == '0'
      ? OPEN_PULSE[i]
      : CLOSED_PULSE[i];
    pwm.setPWM(SERVO_CHANNELS[i], 0, pulse);
  }

  // Blink only after a complete valid command was applied.
  digitalWrite(LED_BUILTIN, !digitalRead(LED_BUILTIN));
  Serial.println("OK");
}


void setup() {
  pinMode(LED_BUILTIN, OUTPUT);
  digitalWrite(LED_BUILTIN, LOW);

  Serial.begin(115200);

  Wire.begin();
  pwm.begin();
  pwm.setPWMFreq(50);
  delay(10);

  // Servos do not move until the first valid command arrives from hand.py.
  Serial.println("READY");
}


void loop() {
  while (Serial.available() > 0) {
    char incoming = Serial.read();

    if (incoming == '\n' || incoming == '\r') {
      if (commandIndex == 6) {
        applyCommand();
      }
      commandIndex = 0;
      continue;
    }

    if (incoming == 'H') {
      commandIndex = 0;
    }

    if (commandIndex < 6) {
      commandBuffer[commandIndex] = incoming;
      commandIndex++;
    } else {
      commandIndex = 0;
    }
  }
}
