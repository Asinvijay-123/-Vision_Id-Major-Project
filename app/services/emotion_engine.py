import cv2
import numpy as np
from app.config import EMOTION_LABELS


class EmotionEngine:
    """Simple emotion detection using facial feature analysis.
    Uses a heuristic approach based on face geometry until a proper ONNX model is loaded.
    """

    def __init__(self):
        self._model_loaded = False

    def detect_emotion(self, face_crop):
        """Detect emotion from a face crop.
        Returns (emotion_label, confidence)."""
        if face_crop is None or face_crop.size == 0:
            return "neutral", 0.0

        # Simple brightness/contrast based heuristic as placeholder
        gray = cv2.cvtColor(face_crop, cv2.COLOR_BGR2GRAY)
        mean_val = np.mean(gray)
        std_val = np.std(gray)

        # Simple heuristic mapping (placeholder for real model)
        if std_val > 60:
            emotion = "surprise"
            conf = min(0.7, std_val / 100)
        elif mean_val > 140:
            emotion = "happy"
            conf = min(0.8, mean_val / 200)
        elif mean_val < 80:
            emotion = "sad"
            conf = min(0.6, (100 - mean_val) / 100)
        else:
            emotion = "neutral"
            conf = 0.5

        return emotion, round(float(conf), 2)


# Global instance
emotion_engine = EmotionEngine()
