import cv2
import asyncio
import json
import time
from fastapi import APIRouter, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select, func
from datetime import date

from app.database import async_session
from app.services.camera import camera
from app.services.face_engine import face_engine
from app.services.emotion_engine import emotion_engine
from app.services.attendance import mark_attendance
from app.services.security import log_security_event
from app.models.person import Person
from app.models.attendance import Attendance
from app.models.emotion_log import EmotionLog

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")

# WebSocket connections for live updates
ws_clients: list[WebSocket] = []

# Throttle: track last time we processed each person / unknown to avoid spamming
_last_processed: dict[str, float] = {}
_PROCESS_COOLDOWN = 5.0  # seconds between processing same person


@router.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    async with async_session() as session:
        today = date.today()
        att_count = await session.execute(
            select(func.count(Attendance.id)).where(Attendance.date == today)
        )
        today_count = att_count.scalar() or 0

        mood_result = await session.execute(
            select(EmotionLog.emotion, func.count(EmotionLog.id).label("cnt"))
            .where(func.date(EmotionLog.timestamp) == today)
            .group_by(EmotionLog.emotion)
            .order_by(func.count(EmotionLog.id).desc())
            .limit(1)
        )
        mood_row = mood_result.first()
        dominant_mood = mood_row[0] if mood_row else "N/A"

        total = await session.execute(select(func.count(Person.id)))
        total_registered = total.scalar() or 0

    return templates.TemplateResponse(request, "dashboard.html", {
        "camera_active": camera.is_active,
        "today_count": today_count,
        "dominant_mood": dominant_mood,
        "total_registered": total_registered,
    })


async def _process_detection(detection: dict, face_crop):
    """Process a single detection: attendance, security, emotion logging, WS broadcast."""
    now = time.time()
    person_id = detection.get("person_id")
    name = detection.get("name", "Unknown")
    key = str(person_id) if person_id else f"unknown_{id(face_crop)}"

    # Throttle
    if key in _last_processed and (now - _last_processed[key]) < _PROCESS_COOLDOWN:
        return
    _last_processed[key] = now

    async with async_session() as session:
        # Auto-mark attendance for known faces
        if person_id is not None:
            await mark_attendance(session, person_id)

            # Log emotion
            emotion = detection.get("emotion", "neutral")
            emo_conf = detection.get("emo_confidence", 0.0)
            emo_log = EmotionLog(
                person_id=person_id,
                emotion=emotion,
                confidence=emo_conf,
            )
            session.add(emo_log)
            await session.commit()

            # Check if blacklisted
            if detection.get("is_blacklisted"):
                await log_security_event(session, "blacklisted", person_id=person_id, frame=face_crop)
        else:
            # Unknown face
            await log_security_event(session, "unknown", frame=face_crop)

    # Broadcast via WebSocket
    ws_data = {
        "type": "detection",
        "person_id": person_id,
        "name": name,
        "similarity": detection.get("similarity", 0.0),
        "emotion": detection.get("emotion", ""),
        "is_blacklisted": detection.get("is_blacklisted", False),
    }
    await broadcast_update(ws_data)


async def _generate_frames():
    """Generator that yields MJPEG frames with face detection overlays."""
    # Build a blacklist lookup
    blacklisted_ids = set()
    try:
        async with async_session() as session:
            result = await session.execute(
                select(Person.id).where(Person.is_blacklisted == True)
            )
            blacklisted_ids = {r[0] for r in result.fetchall()}
    except Exception:
        pass

    frame_count = 0
    while True:
        frame = camera.get_frame()
        if frame is None:
            await asyncio.sleep(0.03)
            continue

        frame_count += 1
        # Only run detection every 3rd frame for performance
        if frame_count % 3 != 0:
            _, buffer = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
            yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + buffer.tobytes() + b"\r\n"
            await asyncio.sleep(0.03)
            continue

        # Detect faces
        faces = face_engine.detect_faces(frame)
        detections = []
        for face in faces:
            person_id, name, similarity = face_engine.recognize(face["crop"])
            emotion, emo_conf = emotion_engine.detect_emotion(face["crop"])
            is_blacklisted = person_id in blacklisted_ids if person_id else False
            det = {
                "bbox": face["bbox"],
                "name": name,
                "similarity": similarity,
                "emotion": emotion,
                "emo_confidence": emo_conf,
                "is_blacklisted": is_blacklisted,
                "person_id": person_id,
            }
            detections.append(det)

            # Process in background (attendance, alerts, WS)
            asyncio.create_task(_process_detection(det, face["crop"]))

        # Draw overlays
        annotated = face_engine.draw_detections(frame, detections)

        # Refresh blacklist every 100 frames
        if frame_count % 100 == 0:
            try:
                async with async_session() as session:
                    result = await session.execute(
                        select(Person.id).where(Person.is_blacklisted == True)
                    )
                    blacklisted_ids = {r[0] for r in result.fetchall()}
            except Exception:
                pass

        _, buffer = cv2.imencode(".jpg", annotated, [cv2.IMWRITE_JPEG_QUALITY, 80])
        yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + buffer.tobytes() + b"\r\n"
        await asyncio.sleep(0.03)


@router.get("/video_feed")
async def video_feed():
    if not camera.is_active:
        try:
            camera.start()
        except RuntimeError:
            return StreamingResponse(
                iter([b"--frame\r\nContent-Type: text/plain\r\n\r\nCamera not available\r\n"]),
                media_type="multipart/x-mixed-replace; boundary=frame",
            )
    return StreamingResponse(
        _generate_frames(),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )


@router.get("/api/stats")
async def get_stats():
    """API endpoint for refreshing dashboard stats."""
    async with async_session() as session:
        today = date.today()
        att_count = await session.execute(
            select(func.count(Attendance.id)).where(Attendance.date == today)
        )
        today_count = att_count.scalar() or 0

        mood_result = await session.execute(
            select(EmotionLog.emotion, func.count(EmotionLog.id).label("cnt"))
            .where(func.date(EmotionLog.timestamp) == today)
            .group_by(EmotionLog.emotion)
            .order_by(func.count(EmotionLog.id).desc())
            .limit(1)
        )
        mood_row = mood_result.first()
        dominant_mood = mood_row[0] if mood_row else "N/A"

    return {"today_count": today_count, "dominant_mood": dominant_mood}


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    ws_clients.append(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        if websocket in ws_clients:
            ws_clients.remove(websocket)


async def broadcast_update(data: dict):
    """Send real-time update to all connected WebSocket clients."""
    message = json.dumps(data)
    disconnected = []
    for ws in ws_clients:
        try:
            await ws.send_text(message)
        except Exception:
            disconnected.append(ws)
    for ws in disconnected:
        if ws in ws_clients:
            ws_clients.remove(ws)
