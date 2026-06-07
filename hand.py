import glob
import time
from collections import deque

import cv2
import mediapipe as mp
import serial


# Arduino port used by this project.
SERIAL_PORT = "/dev/tty.usbmodem1101"
BAUD_RATE = 115200
CAMERA_INDEX = 0

SEND_INTERVAL = 0.10
FILTER_FRAMES = 5

FINGER_NAMES = ["T", "I", "M", "R", "P"]


def find_arduino_port():
    if SERIAL_PORT:
        return SERIAL_PORT

    ports = sorted(
        glob.glob("/dev/tty.usbmodem*") + glob.glob("/dev/tty.usbserial*")
    )
    if not ports:
        raise RuntimeError("Arduino not found. Connect it and try again.")
    return ports[0]


def thumb_is_open(landmarks, handedness):
    tip_x = landmarks[4].x
    ip_x = landmarks[3].x

    if handedness == "Right":
        return tip_x < ip_x
    return tip_x > ip_x


def read_finger_states(landmarks, handedness):
    # The Arduino protocol uses 0=open and 1=closed.
    states = [0 if thumb_is_open(landmarks, handedness) else 1]

    for tip, pip in [(8, 6), (12, 10), (16, 14), (20, 18)]:
        is_open = landmarks[tip].y < landmarks[pip].y
        states.append(0 if is_open else 1)

    return states


def majority_states(history):
    output = []
    for finger in range(5):
        closed_votes = sum(frame[finger] for frame in history)
        output.append(1 if closed_votes > len(history) / 2 else 0)
    return output


def make_command(states):
    # Example: H01001\n
    return "H" + "".join(str(state) for state in states) + "\n"


def main():
    port = find_arduino_port()
    print(f"Connecting to Arduino on {port}...")

    arduino = serial.Serial(port, BAUD_RATE, timeout=1)
    time.sleep(2.5)
    arduino.reset_output_buffer()

    startup = arduino.readline().decode("ascii", errors="replace").strip()
    print(f"Arduino startup reply: {startup or 'NO REPLY'}")

    arduino.write(b"H00000\n")
    arduino.flush()
    test_reply = arduino.readline().decode("ascii", errors="replace").strip()
    if test_reply != "OK":
        arduino.close()
        raise RuntimeError(
            f"Arduino did not confirm the test command. Reply: {test_reply or 'NO REPLY'}"
        )

    print("Connected to Arduino and command test passed.")

    mp_hands = mp.solutions.hands
    mp_draw = mp.solutions.drawing_utils
    hands = mp_hands.Hands(
        max_num_hands=1,
        min_detection_confidence=0.7,
        min_tracking_confidence=0.7,
    )

    camera = cv2.VideoCapture(CAMERA_INDEX)
    if not camera.isOpened():
        arduino.close()
        raise RuntimeError("Camera could not be opened.")

    history = deque(maxlen=FILTER_FRAMES)
    last_send_time = 0.0

    print("Tracking started. Press q in the camera window to quit.")

    try:
        while True:
            ok, frame = camera.read()
            if not ok:
                continue

            frame = cv2.flip(frame, 1)
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            result = hands.process(rgb)

            display_text = "No hand detected"

            if result.multi_hand_landmarks:
                hand = result.multi_hand_landmarks[0]
                mp_draw.draw_landmarks(frame, hand, mp_hands.HAND_CONNECTIONS)

                handedness = "Right"
                if result.multi_handedness:
                    handedness = result.multi_handedness[0].classification[0].label

                measured = read_finger_states(hand.landmark, handedness)
                history.append(measured)
                states = majority_states(history)

                now = time.monotonic()
                if now - last_send_time >= SEND_INTERVAL:
                    command = make_command(states)
                    arduino.write(command.encode("ascii"))
                    arduino.flush()
                    last_send_time = now
                    reply = arduino.readline().decode("ascii", errors="replace").strip()
                    print(f"Sent {command.strip()} | Arduino: {reply or 'NO REPLY'}")

                display_text = " ".join(
                    f"{name}:{state}" for name, state in zip(FINGER_NAMES, states)
                )
            else:
                history.clear()

            cv2.putText(
                frame,
                display_text,
                (20, 45),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.8,
                (0, 255, 0),
                2,
            )
            cv2.imshow("Bionic Hand", frame)

            if cv2.waitKey(1) & 0xFF == ord("q"):
                break
    finally:
        camera.release()
        hands.close()
        arduino.close()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
