import cv2
import numpy as np
from app.config import FACE_DETECTION_CONFIDENCE, FACE_RECOGNITION_THRESHOLD


class FaceEngine:
    """Face detection using OpenCV + recognition via encoding comparison."""

    def __init__(self):
        # Use OpenCV's built-in Haar cascade for face detection
        self.face_cascade = cv2.CascadeClassifier(
            cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        )
        self.min_confidence = FACE_DETECTION_CONFIDENCE
        # Stored encodings: list of (person_id, name, encoding_vector)
        self._known_faces = []

    def load_known_faces(self, faces: list):
        """Load known faces. Each item: (person_id, name, encoding_bytes)"""
        self._known_faces = []
        for person_id, name, encoding_bytes in faces:
            if encoding_bytes:
                vec = np.frombuffer(encoding_bytes, dtype=np.float32)
                self._known_faces.append((person_id, name, vec))

    def detect_faces(self, frame):
        """Detect faces in a frame. Returns list of (bbox, face_crop, confidence)."""
        h, w = frame.shape[:2]
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        # detectMultiScale returns list of (x, y, w, h)
        raw_detections = self.face_cascade.detectMultiScale(
            gray,
            scaleFactor=1.1,
            minNeighbors=5,
            minSize=(60, 60),
        )
        faces = []
        for (x, y, bw, bh) in raw_detections:
            x2 = min(w, x + bw)
            y2 = min(h, y + bh)
            face_crop = frame[y:y2, x:x2]
            faces.append({
                "bbox": (x, y, x2, y2),
                "confidence": 0.85,  # Haar doesn't give confidence; use fixed value
                "crop": face_crop,
            })
        return faces

    def compute_encoding(self, face_crop):
        """Compute a simple encoding from a face crop using histogram + resize features."""
        if face_crop is None or face_crop.size == 0:
            return None
        # Resize to standard size
        resized = cv2.resize(face_crop, (64, 64))
        # Convert to grayscale
        gray = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)
        # Use LBP-like histogram as encoding
        hist = cv2.calcHist([gray], [0], None, [128], [0, 256])
        hist = cv2.normalize(hist, hist).flatten()
        return hist.astype(np.float32)

    def recognize(self, face_crop):
        """Try to match a face crop against known faces.
        Returns (person_id, name, similarity) or (None, "Unknown", 0.0)"""
        encoding = self.compute_encoding(face_crop)
        if encoding is None or not self._known_faces:
            return None, "Unknown", 0.0

        best_match = (None, "Unknown", 0.0)
        for person_id, name, known_enc in self._known_faces:
            # Cosine similarity
            dot = np.dot(encoding, known_enc)
            norm = np.linalg.norm(encoding) * np.linalg.norm(known_enc)
            if norm == 0:
                continue
            similarity = dot / norm
            if similarity > best_match[2]:
                best_match = (person_id, name, float(similarity))

        if best_match[2] >= FACE_RECOGNITION_THRESHOLD:
            return best_match
        return None, "Unknown", float(best_match[2])

    def draw_detections(self, frame, detections):
        """Draw bounding boxes and labels on frame. Returns annotated frame."""
        annotated = frame.copy()
        for det in detections:
            x1, y1, x2, y2 = det["bbox"]
            name = det.get("name", "Unknown")
            similarity = det.get("similarity", 0.0)
            emotion = det.get("emotion", "")
            is_blacklisted = det.get("is_blacklisted", False)

            # Color: green=known, red=blacklisted, yellow=unknown
            if is_blacklisted:
                color = (0, 0, 255)  # red
            elif name != "Unknown":
                color = (0, 255, 0)  # green
            else:
                color = (0, 255, 255)  # yellow

            # Draw box
            cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 2)

            # Label
            label = f"{name} ({similarity:.0%})"
            if emotion:
                label += f" | {emotion}"

            # Background for text
            (tw, th), _ = cv2.getTextSize(
                label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1
            )
            cv2.rectangle(annotated, (x1, y1 - th - 10), (x1 + tw, y1), color, -1)
            cv2.putText(
                annotated, label, (x1, y1 - 5),
                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 1
            )

        return annotated


# Global instance
face_engine = FaceEngine()
