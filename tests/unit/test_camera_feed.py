
import cv2
import time

CAMERA_INDEX = 0

camera = cv2.VideoCapture(
    CAMERA_INDEX,
    cv2.CAP_AVFOUNDATION,  # macOS camera backend
)

print("Camera opened:", camera.isOpened())

if not camera.isOpened():
    raise RuntimeError("Could not open camera.")

frame_count = 0
last_report = time.monotonic()

try:
    while True:
        success, frame = camera.read()

        if not success or frame is None:
            print("Frame read failed")
            time.sleep(0.2)
            continue

        frame_count += 1

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

        cv2.imshow("RoomOS Camera Test", frame)

        if time.monotonic() - last_report >= 2:
            print({
                "frames_received": frame_count,
                "resolution": frame.shape[:2],
                "brightness_mean": round(float(gray.mean()), 2),
                "brightness_std": round(float(gray.std()), 2),
            })

            last_report = time.monotonic()

        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

finally:
    camera.release()
    cv2.destroyAllWindows()
