import os
from pathlib import Path

# Base directory
BASE_DIR = Path(__file__).resolve().parent.parent

# Database
DATABASE_URL = f"sqlite+aiosqlite:///{BASE_DIR / 'data' / 'visionid.db'}"

# Uploads
UPLOADS_DIR = BASE_DIR / "static" / "uploads"
STRANGERS_DIR = BASE_DIR / "data" / "strangers"

# Camera
CAMERA_SOURCE = 0  # 0 = default webcam, or IP camera URL
CAMERA_WIDTH = 640
CAMERA_HEIGHT = 480

# Face detection
FACE_DETECTION_CONFIDENCE = 0.5  # min confidence for mediapipe face detection
FACE_RECOGNITION_THRESHOLD = 0.6  # cosine similarity threshold for match

# Attendance
CLASS_START_TIME = "09:00"  # HH:MM format
CLASS_LATE_CUTOFF = "09:15"  # after this = late
CLASS_END_TIME = "17:00"

# Alerts
ALERT_ON_UNKNOWN = True
ALERT_ON_BLACKLISTED = True
SAVE_STRANGER_SNAPSHOTS = True

# Emotion labels
EMOTION_LABELS = ["angry", "disgust", "fear", "happy", "sad", "surprise", "neutral"]

# Ensure directories exist
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
STRANGERS_DIR.mkdir(parents=True, exist_ok=True)
(BASE_DIR / "data").mkdir(parents=True, exist_ok=True)
