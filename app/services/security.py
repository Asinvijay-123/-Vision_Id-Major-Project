import cv2
import os
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.security_log import SecurityLog
from app.config import STRANGERS_DIR, SAVE_STRANGER_SNAPSHOTS


async def log_security_event(
    session: AsyncSession,
    event_type: str,
    person_id: int | None = None,
    frame=None,
) -> SecurityLog:
    """Log a security event. Save snapshot for strangers."""
    snapshot_path = None

    if frame is not None and event_type in ("unknown", "blacklisted") and SAVE_STRANGER_SNAPSHOTS:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        filename = f"{event_type}_{timestamp}.jpg"
        filepath = os.path.join(str(STRANGERS_DIR), filename)
        cv2.imwrite(filepath, frame)
        snapshot_path = f"data/strangers/{filename}"

    log = SecurityLog(
        person_id=person_id,
        event_type=event_type,
        snapshot_path=snapshot_path,
        is_stranger=(event_type == "unknown"),
    )
    session.add(log)
    await session.commit()
    return log
