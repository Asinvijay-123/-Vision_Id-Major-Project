from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Boolean
from sqlalchemy.sql import func
from app.database import Base


class SecurityLog(Base):
    __tablename__ = "security_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    person_id = Column(Integer, ForeignKey("persons.id"), nullable=True)  # null = unknown
    event_type = Column(String(30), nullable=False)  # entry, exit, unknown, blacklisted
    snapshot_path = Column(String(255), nullable=True)
    is_stranger = Column(Boolean, default=False)
    timestamp = Column(DateTime, server_default=func.now())
