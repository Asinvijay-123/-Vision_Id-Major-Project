import os
from datetime import date, timedelta
from fastapi import APIRouter, Request, Query
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select, func, and_

from app.database import async_session
from app.models.security_log import SecurityLog
from app.models.person import Person
from app.config import STRANGERS_DIR

router = APIRouter(prefix="/security", tags=["security"])
templates = Jinja2Templates(directory="app/templates")


@router.get("/", response_class=HTMLResponse)
async def security_page(
    request: Request,
    filter_type: str = Query("all", pattern="^(all|unknown|blacklisted|entry)$"),
    days: int = Query(7, ge=1, le=90),
):
    since = date.today() - timedelta(days=days)

    async with async_session() as session:
        stmt = (
            select(SecurityLog, Person.name)
            .outerjoin(Person, SecurityLog.person_id == Person.id)
            .where(SecurityLog.timestamp >= since.isoformat())
            .order_by(SecurityLog.timestamp.desc())
        )
        if filter_type != "all":
            stmt = stmt.where(SecurityLog.event_type == filter_type)

        result = await session.execute(stmt)
        rows = result.all()

        logs = []
        for log, pname in rows:
            logs.append({
                "id": log.id,
                "event_type": log.event_type,
                "person_name": pname or "Unknown",
                "is_stranger": log.is_stranger,
                "snapshot_path": log.snapshot_path,
                "timestamp": log.timestamp.strftime("%Y-%m-%d %H:%M:%S") if log.timestamp else "-",
            })

        # Stats
        total_alerts = len(logs)
        unknown_count = sum(1 for l in logs if l["event_type"] == "unknown")
        blacklisted_count = sum(1 for l in logs if l["event_type"] == "blacklisted")

        # Stranger gallery
        stranger_images = []
        strangers_dir = str(STRANGERS_DIR)
        if os.path.isdir(strangers_dir):
            files = sorted(os.listdir(strangers_dir), reverse=True)[:20]
            stranger_images = [f"data/strangers/{f}" for f in files if f.endswith(('.jpg', '.png'))]

    return templates.TemplateResponse(request, "security.html", {
        "logs": logs,
        "filter_type": filter_type,
        "days": days,
        "total_alerts": total_alerts,
        "unknown_count": unknown_count,
        "blacklisted_count": blacklisted_count,
        "stranger_images": stranger_images,
    })
