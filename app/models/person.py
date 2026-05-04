from sqlalchemy import Column, Integer, String, LargeBinary, DateTime, Boolean
from sqlalchemy.sql import func
from app.database import Base


class Person(Base):
    __tablename__ = "persons"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False)
    photo_path = Column(String(255), nullable=True)  # path to primary photo
    encoding = Column(LargeBinary, nullable=True)  # face encoding as bytes (numpy array)
    is_blacklisted = Column(Boolean, default=False)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())
