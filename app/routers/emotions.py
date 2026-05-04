from datetime import date, timedelta
from fastapi import APIRouter, Request, Query
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select, func, and_

from app.database import async_session
from app.models.emotion_log import EmotionLog
from app.models.person import Person
from app.config import EMOTION_LABELS

router = APIRouter(prefix="/emotions", tags=["emotions"])
templates = Jinja2Templates(directory="app/templates")


@router.get("/", response_class=HTMLResponse)
async def emotions_page(
    request: Request,
    days: int = Query(7, ge=1, le=90),
):
    since = date.today() - timedelta(days=days)

    async with async_session() as session:
        # Emotion distribution
        dist_stmt = (
            select(EmotionLog.emotion, func.count(EmotionLog.id))
            .where(EmotionLog.timestamp >= since.isoformat())
            .group_by(EmotionLog.emotion)
        )
        dist_result = await session.execute(dist_stmt)
        distribution = {row[0]: row[1] for row in dist_result.all()}

        # Per-person emotion summary
        person_stmt = (
            select(Person.name, EmotionLog.emotion, func.count(EmotionLog.id))
            .join(Person, EmotionLog.person_id == Person.id)
            .where(EmotionLog.timestamp >= since.isoformat())
            .group_by(Person.name, EmotionLog.emotion)
            .order_by(Person.name)
        )
        person_result = await session.execute(person_stmt)
        person_data = {}
        for pname, emotion, count in person_result.all():
            if pname not in person_data:
                person_data[pname] = {}
            person_data[pname][emotion] = count

        # Dominant emotion per person
        person_dominant = {}
        for pname, emotions in person_data.items():
            dominant = max(emotions, key=emotions.get)
            person_dominant[pname] = dominant

        # Recent logs
        recent_stmt = (
            select(EmotionLog, Person.name)
            .outerjoin(Person, EmotionLog.person_id == Person.id)
            .where(EmotionLog.timestamp >= since.isoformat())
            .order_by(EmotionLog.timestamp.desc())
            .limit(50)
        )
        recent_result = await session.execute(recent_stmt)
        recent_logs = []
        for elog, pname in recent_result.all():
            recent_logs.append({
                "person_name": pname or "Unknown",
                "emotion": elog.emotion,
                "confidence": round(elog.confidence * 100, 1) if elog.confidence else 0,
                "timestamp": elog.timestamp.strftime("%Y-%m-%d %H:%M") if elog.timestamp else "-",
            })

        total_logs = sum(distribution.values())

    # Emotion emoji map
    emoji_map = {
        "happy": "😊", "sad": "😢", "angry": "😠", "neutral": "😐",
        "surprise": "😲", "fear": "😨", "disgust": "🤢",
    }

    return templates.TemplateResponse(request, "emotions.html", {
        "distribution": distribution,
        "person_dominant": person_dominant,
        "recent_logs": recent_logs,
        "total_logs": total_logs,
        "days": days,
        "emoji_map": emoji_map,
        "emotion_labels": EMOTION_LABELS,
    })


@router.get("/api/chart-data")
async def chart_data(days: int = Query(7, ge=1, le=90)):
    """Return emotion data formatted for Chart.js."""
    since = date.today() - timedelta(days=days)

    async with async_session() as session:
        # Daily emotion counts
        stmt = (
            select(
                func.date(EmotionLog.timestamp),
                EmotionLog.emotion,
                func.count(EmotionLog.id),
            )
            .where(EmotionLog.timestamp >= since.isoformat())
            .group_by(func.date(EmotionLog.timestamp), EmotionLog.emotion)
            .order_by(func.date(EmotionLog.timestamp))
        )
        result = await session.execute(stmt)
        rows = result.all()

    # Pivot into chart format
    dates_set = sorted(set(str(r[0]) for r in rows))
    datasets = {}
    for d, emotion, count in rows:
        if emotion not in datasets:
            datasets[emotion] = {}
        datasets[emotion][str(d)] = count

    color_map = {
        "happy": "#66BB6A", "sad": "#42A5F5", "angry": "#EF5350",
        "neutral": "#78909C", "surprise": "#FFA726", "fear": "#AB47BC",
        "disgust": "#8D6E63",
    }

    chart = {
        "labels": dates_set,
        "datasets": [
            {
                "label": emotion.title(),
                "data": [datasets[emotion].get(d, 0) for d in dates_set],
                "borderColor": color_map.get(emotion, "#999"),
                "backgroundColor": color_map.get(emotion, "#999") + "33",
                "fill": True,
            }
            for emotion in datasets
        ],
    }
    return JSONResponse(chart)
