
import logging
import threading
import time
from collections import deque
from datetime import datetime, timezone

try:
    import cv2
except ImportError:
    cv2 = None


logger = logging.getLogger(__name__)


class PresenceService:
    """
    This service owns the webcam capture thread, motion detection and recent activity state. It retains events in memory, but never stores frames or video.
    Camera capture runs on a dedicated thread, so it cannot block FastAPI's asynchronous event loop.

    If the camera is disconnected, the service retries every five seconds.

    The background subtractor learns the normal room background. Movement is identified as a deviation from it.

    Three consecutive motion frames are required before activity is registered.

    Activity remains active for 60 seconds after the last detected movement.
    
    """
    def __init__(
        self,
        camera_index: int = 0,
        width: int = 640,
        height: int = 480,
        fps: int = 5,
        processing_width: int = 320,
        min_contour_area: int = 700,
        confirm_frames: int = 3,
        warmup_frames: int = 30,
        presence_timeout_seconds: int = 60,
        event_service=None, # to persist events to a database, if provided
    ):
        self.camera_index = camera_index
        self.width = width
        self.height = height
        self.fps = fps
        self.processing_width = processing_width
        self.min_contour_area = min_contour_area
        self.confirm_frames = confirm_frames
        self.warmup_frames = warmup_frames
        self.presence_timeout = presence_timeout_seconds

        self._stop_event = threading.Event()
        self._thread = None
        self._lock = threading.Lock()

        self._camera_available = False
        self._last_error = None
        self._motion_detected = False
        self._last_motion_at = None
        self._activity_active = False

        self._events = deque(maxlen=50)

        self._frames_processed = 0
        self._last_frame_at = None
        self._largest_contour_area = 0.0

        self.event_service = event_service

        # Preserve the latest frame in memory to stream and display if needed
        self._latest_frame = None

    def start(self):
        if cv2 is None:
            self._last_error = "OpenCV is not installed."
            logger.error(self._last_error)
            return

        if self._thread and self._thread.is_alive():
            return

        self._stop_event.clear()

        self._thread = threading.Thread(
            target=self._capture_loop,
            name="roomos-camera",
            daemon=True,
        )
        self._thread.start()

    def stop(self):
        self._stop_event.set()

        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=5)

        if self._thread and self._thread.is_alive():
            logger.warning("Camera thread did not stop within timeout.")

    def get_state(self) -> dict:
        with self._lock:
            if not self._camera_available:
                activity_state = "unknown"
            elif self._activity_active:
                activity_state = "recent_activity"
            else:
                activity_state = "no_recent_activity"

            last_motion = self._last_motion_at

            return {
                "camera_available": self._camera_available,
                "activity_state": activity_state,
                "motion_detected": self._motion_detected,
                "last_motion_at": (
                    datetime.fromtimestamp(
                        last_motion,
                        tz=timezone.utc,
                    ).isoformat()
                    if last_motion is not None
                    else None
                ),
                "last_error": self._last_error,
                "events": list(self._events)[-10:],
            }


    def _record_event_locked(self, event_type: str):
        event = {
            "event_type": event_type,
            "occurred_at": datetime.now(
                timezone.utc
            ).isoformat(),
        }

        # Preserve the existing lightweight in-memory history.
        self._events.append(event)

        # Persist the event independently.
        if self.event_service is not None:
            try:
                self.event_service.publish(
                    event_type=event_type,
                    source="presence",
                    data={},
                )
            except Exception:
                logger.exception(
                    "Failed to persist presence event: %s",
                    event_type,
                )


    def _set_unavailable(self, error: str):
        with self._lock:
            if self._camera_available:
                self._record_event_locked("camera_unavailable")

            self._camera_available = False
            self._motion_detected = False
            self._activity_active = False
            self._last_motion_at = None
            self._last_error = error
            # Could not read a frame, dont display an old image if the camera disconnects
            self._latest_frame = None
            self._last_frame_at = None

    def _capture_loop(self):
        reconnect_delay = 5

        while not self._stop_event.is_set():
            camera = None

            try:
                camera = cv2.VideoCapture(self.camera_index)

                camera.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
                camera.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
                camera.set(cv2.CAP_PROP_FPS, self.fps)

                if not camera.isOpened():
                    self._set_unavailable(
                        f"Unable to open camera {self.camera_index}"
                    )
                    camera.release()
                    self._stop_event.wait(reconnect_delay)
                    continue

                # with self._lock:
                #     self._camera_available = True
                #     self._last_error = None

                logger.info(
                    "Camera opened successfully: index=%s",
                    self.camera_index,
                )

                background = cv2.createBackgroundSubtractorMOG2(
                    history=300,
                    varThreshold=32,
                    detectShadows=False,
                )

                frame_count = 0
                motion_streak = 0
                frame_interval = 1.0 / max(1, self.fps)
                last_diagnostic_log = time.monotonic()
                while not self._stop_event.is_set():
                    frame_started = time.monotonic()

                    # success, frame = camera.read()
                    success, frame = camera.read()

                    if not success or frame is None or frame.size == 0:
                        raise RuntimeError(
                            "Camera opened but failed to provide a valid frame."
                        )

                    with self._lock:
                        if not self._camera_available:
                            self._record_event_locked("camera_available")
                        # Successful frame read indicates the camera is available.
                        self._camera_available = True
                        self._last_error = None
                        self._frames_processed += 1
                        self._last_frame_at = time.time()
                        self._latest_frame = frame.copy() # OpenCV's frame is a NumPy array. Copying it gives the preview a stable snapshot that isn't affected when the capture thread reads the next frame.


                    frame_count += 1

                    motion, area = self._detect_motion(
                        frame,
                        background,
                    )

                    with self._lock:
                        self._largest_contour_area = area

                    if frame_count <= self.warmup_frames:
                        motion = False
                        motion_streak = 0
                    elif motion:
                        motion_streak += 1
                    else:
                        motion_streak = 0

                    confirmed_motion = (
                        motion_streak >= self.confirm_frames
                    )

                    self._update_activity(
                        motion=motion,
                        confirmed_motion=confirmed_motion,
                    )

                    elapsed = time.monotonic() - frame_started
                    self._stop_event.wait(
                        max(0, frame_interval - elapsed)
                    )

                    if time.monotonic() - last_diagnostic_log >= 5:
                        logger.debug(
                            "Camera diagnostics: frames=%s, "
                            "motion=%s, largest_contour_area=%.2f, "
                            "motion_streak=%s",
                            self._frames_processed,
                            motion,
                            area,
                            motion_streak,
                        )

                        last_diagnostic_log = time.monotonic()

            except Exception:
                logger.exception("Camera capture failed.")
                self._set_unavailable("Camera capture failed.")

            finally:
                if camera is not None:
                    camera.release()

            if not self._stop_event.is_set():
                logger.info("Retrying camera connection.")
                self._stop_event.wait(reconnect_delay)

    def _detect_motion(self, frame, background):
        original_height, original_width = frame.shape[:2]

        resized_height = max(
            1,
            int(
                original_height
                * self.processing_width
                / original_width
            ),
        )

        frame = cv2.resize(
            frame,
            (self.processing_width, resized_height),
        )

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        gray = cv2.GaussianBlur(gray, (5, 5), 0)

        mask = background.apply(gray)

        _, mask = cv2.threshold(
            mask,
            200,
            255,
            cv2.THRESH_BINARY,
        )

        kernel = cv2.getStructuringElement(
            cv2.MORPH_RECT,
            (3, 3),
        )

        mask = cv2.morphologyEx(
            mask,
            cv2.MORPH_OPEN,
            kernel,
        )

        contours, _ = cv2.findContours(
            mask,
            cv2.RETR_EXTERNAL,
            cv2.CHAIN_APPROX_SIMPLE,
        )

        largest_area = max(
            (cv2.contourArea(contour) for contour in contours),
            default=0,
        )

        return (
            largest_area >= self.min_contour_area,
            largest_area,
        )

    def _update_activity(
        self,
        motion: bool,
        confirmed_motion: bool,
    ):
        now = time.time()

        with self._lock:
            previous_activity = self._activity_active

            if confirmed_motion:
                self._last_motion_at = now

            current_activity = (
                self._last_motion_at is not None
                and now - self._last_motion_at
                <= self.presence_timeout
            )

            self._activity_active = current_activity
            self._motion_detected = motion

            if not previous_activity and current_activity:
                self._record_event_locked("activity_detected")

            elif previous_activity and not current_activity:
                self._record_event_locked("activity_timed_out")

    def get_snapshot_jpeg(
        self,
        quality: int = 75,
    ) -> tuple[bytes, float]:

        if cv2 is None:
            raise CameraUnavailable("OpenCV is unavailable.")

        if not 40 <= quality <= 95:
            raise ValueError("JPEG quality must be between 40 and 95.")

        with self._lock:
            if (
                not self._camera_available
                or self._latest_frame is None
                or self._last_frame_at is None
            ):
                raise CameraUnavailable(
                    "Camera is unavailable or no frame has been received."
                )

            # Take a stable copy while holding the lock.
            frame = self._latest_frame.copy()
            captured_at = self._last_frame_at

        # JPEG encoding happens outside the lock.
        success, encoded = cv2.imencode(
            ".jpg",
            frame,
            [cv2.IMWRITE_JPEG_QUALITY, quality],
        )

        if not success:
            raise RuntimeError("Unable to encode camera snapshot.")

        return encoded.tobytes(), captured_at


class CameraUnavailable(RuntimeError):
    pass

