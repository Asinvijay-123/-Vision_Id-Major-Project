import cv2
import threading
import time
from app.config import CAMERA_SOURCE, CAMERA_WIDTH, CAMERA_HEIGHT


class CameraManager:
    """Singleton camera manager that provides frames to all consumers."""

    _instance = None
    _lock = threading.Lock()

    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return
        self._initialized = True
        self.cap = None
        self.frame = None
        self.running = False
        self._read_lock = threading.Lock()
        self._thread = None
        self.source = CAMERA_SOURCE
        self.width = CAMERA_WIDTH
        self.height = CAMERA_HEIGHT

    def start(self):
        if self.running:
            return
        self.cap = cv2.VideoCapture(self.source)
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
        if not self.cap.isOpened():
            raise RuntimeError(f"Cannot open camera source: {self.source}")
        self.running = True
        self._thread = threading.Thread(target=self._capture_loop, daemon=True)
        self._thread.start()

    def _capture_loop(self):
        while self.running:
            ret, frame = self.cap.read()
            if ret:
                with self._read_lock:
                    self.frame = frame
            else:
                time.sleep(0.01)

    def get_frame(self):
        with self._read_lock:
            return self.frame.copy() if self.frame is not None else None

    def stop(self):
        self.running = False
        if self._thread:
            self._thread.join(timeout=2)
        if self.cap:
            self.cap.release()
            self.cap = None
        self.frame = None

    @property
    def is_active(self):
        return self.running and self.cap is not None and self.cap.isOpened()

    def update_source(self, source):
        self.stop()
        self.source = source
        self.start()


# Global instance
camera = CameraManager()
