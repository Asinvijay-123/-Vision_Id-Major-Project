from datetime import date, datetime, time
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.attendance import Attendance
from app.config import CLASS_START_TIME, CLASS_LATE_CUTOFF


def _parse_time(t_str: str) -> time:
    parts = t_str.split(":")
    return time(int(parts[0]), int(parts[1]))


async def mark_attendance(session: AsyncSession, person_id: int) -> Attendance | None:
    """Mark attendance for a person. Deduplicates by date. Returns the record."""
    today = date.today()
    now = datetime.now()

    # Check if already marked today
    stmt = select(Attendance).where(
        Attendance.person_id == person_id,
        Attendance.date == today,
    )
    result = await session.execute(stmt)
    existing = result.scalar_one_or_none()

    if existing:
        # Update last_seen
        existing.last_seen = now
        await session.commit()
        return existing

    # Determine on_time or late
    late_cutoff = _parse_time(CLASS_LATE_CUTOFF)
    status = "late" if now.time() > late_cutoff else "on_time"

    record = Attendance(
        person_id=person_id,
        date=today,
        first_seen=now,
        last_seen=now,
        status=status,
    )
    session.add(record)
    await session.commit()
    return record


async def get_today_attendance(session: AsyncSession) -> list:
    today = date.today()
    stmt = select(Attendance).where(Attendance.date == today)
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def get_today_count(session: AsyncSession) -> int:
    today = date.today()
    stmt = select(Attendance).where(Attendance.date == today)
    result = await session.execute(stmt)
    return len(result.scalars().all())
