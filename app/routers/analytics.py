from datetime import date, timedelta
from fastapi import APIRouter, Request, Query
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select, func, and_

from app.database import async_session
from app.models.attendance import Attendance
from app.models.security_log import SecurityLog
from app.models.emotion_log import EmotionLog
from app.models.person import Person

router = APIRouter(prefix="/analytics", tags=["analytics"])
templates = Jinja2Templates(directory="app/templates")


@router.get("/", response_class=HTMLResponse)
async def analytics_page(
    request: Request,
    days: int = Query(30, ge=1, le=365),
):
    since = date.today() - timedelta(days=days)

    async with async_session() as session:
        # Total people
        pcount = await session.scalar(select(func.count(Person.id)))

        # Attendance stats
        att_stmt = select(func.count(Attendance.id)).where(Attendance.date >= since)
        att_count = await session.scalar(att_stmt) or 0

        on_time_count = await session.scalar(
            select(func.count(Attendance.id)).where(
                and_(Attendance.date >= since, Attendance.status == "on_time")
            )
        ) or 0

        late_count = await session.scalar(
            select(func.count(Attendance.id)).where(
                and_(Attendance.date >= since, Attendance.status == "late")
            )
        ) or 0

        punctuality_rate = round(on_time_count / att_count * 100, 1) if att_count else 0

        # Security stats
        sec_count = await session.scalar(
            select(func.count(SecurityLog.id)).where(SecurityLog.timestamp >= since.isoformat())
        ) or 0

        stranger_count = await session.scalar(
            select(func.count(SecurityLog.id)).where(
                and_(SecurityLog.timestamp >= since.isoformat(), SecurityLog.event_type == "unknown")
            )
        ) or 0

        # Emotion stats
        emo_count = await session.scalar(
            select(func.count(EmotionLog.id)).where(EmotionLog.timestamp >= since.isoformat())
        ) or 0

        # Top attendees
        top_stmt = (
            select(Person.name, func.count(Attendance.id).label("count"))
            .join(Person, Attendance.person_id == Person.id)
            .where(Attendance.date >= since)
            .group_by(Person.name)
            .order_by(func.count(Attendance.id).desc())
            .limit(10)
        )
        top_result = await session.execute(top_stmt)
        top_attendees = [{"name": r[0], "count": r[1]} for r in top_result.all()]

    return templates.TemplateResponse(request, "analytics.html", {
        "days": days,
        "total_people": pcount or 0,
        "att_count": att_count,
        "on_time_count": on_time_count,
        "late_count": late_count,
        "punctuality_rate": punctuality_rate,
        "sec_count": sec_count,
        "stranger_count": stranger_count,
        "emo_count": emo_count,
        "top_attendees": top_attendees,
    })


@router.get("/api/attendance-chart")
async def attendance_chart(days: int = Query(30, ge=1, le=365)):
    since = date.today() - timedelta(days=days)

    async with async_session() as session:
        stmt = (
            select(Attendance.date, Attendance.status, func.count(Attendance.id))
            .where(Attendance.date >= since)
            .group_by(Attendance.date, Attendance.status)
            .order_by(Attendance.date)
        )
        result = await session.execute(stmt)
        rows = result.all()

    dates_set = sorted(set(str(r[0]) for r in rows))
    on_time_data = {}
    late_data = {}
    for d, status, count in rows:
        if status == "on_time":
            on_time_data[str(d)] = count
        else:
            late_data[str(d)] = count

    return JSONResponse({
        "labels": dates_set,
        "datasets": [
            {
                "label": "On Time",
                "data": [on_time_data.get(d, 0) for d in dates_set],
                "backgroundColor": "#66BB6A",
            },
            {
                "label": "Late",
                "data": [late_data.get(d, 0) for d in dates_set],
                "backgroundColor": "#FFA726",
            },
        ],
    })


@router.get("/api/security-chart")
async def security_chart(days: int = Query(30, ge=1, le=365)):
    since = date.today() - timedelta(days=days)

    async with async_session() as session:
        stmt = (
            select(
                func.date(SecurityLog.timestamp),
                SecurityLog.event_type,
                func.count(SecurityLog.id),
            )
            .where(SecurityLog.timestamp >= since.isoformat())
            .group_by(func.date(SecurityLog.timestamp), SecurityLog.event_type)
            .order_by(func.date(SecurityLog.timestamp))
        )
        result = await session.execute(stmt)
        rows = result.all()

    dates_set = sorted(set(str(r[0]) for r in rows))
    datasets = {}
    color_map = {"unknown": "#FFA726", "blacklisted": "#EF5350", "entry": "#66BB6A"}
    for d, etype, count in rows:
        if etype not in datasets:
            datasets[etype] = {}
        datasets[etype][str(d)] = count

    return JSONResponse({
        "labels": dates_set,
        "datasets": [
            {
                "label": etype.title(),
                "data": [datasets[etype].get(d, 0) for d in dates_set],
                "borderColor": color_map.get(etype, "#999"),
                "backgroundColor": color_map.get(etype, "#999") + "33",
                "fill": True,
            }
            for etype in datasets
        ],
    })
