from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey
from sqlalchemy.sql import func
from app.database import Base


class EmotionLog(Base):
    __tablename__ = "emotion_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    person_id = Column(Integer, ForeignKey("persons.id"), nullable=True)
    emotion = Column(String(20), nullable=False)  # happy, sad, angry, neutral, etc.
    confidence = Column(Float, default=0.0)
    timestamp = Column(DateTime, server_default=func.now())
