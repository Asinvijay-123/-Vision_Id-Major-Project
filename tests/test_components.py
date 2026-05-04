"""Quick integration test for Vision ID Phase 1 & 2 components."""
import asyncio
import numpy as np
import cv2
import pytest


@pytest.mark.asyncio
async def test_database():
    from app.database import init_db, async_session, engine
    from app.models.person import Person
    from app.models.attendance import Attendance
    from app.models.security_log import SecurityLog
    from app.models.emotion_log import EmotionLog
    from sqlalchemy import select, text

    await init_db()
    async with async_session() as s:
        result = await s.execute(text("SELECT name FROM sqlite_master WHERE type='table'"))
        tables = [r[0] for r in result.fetchall()]
        print(f"  Tables: {tables}")
        assert "persons" in tables
        assert "attendance" in tables
        assert "security_logs" in tables
        assert "emotion_logs" in tables

        # CRUD test
        p = Person(name="Test User", is_blacklisted=False)
        s.add(p)
        await s.commit()
        pid = p.id

        result = await s.execute(select(Person).where(Person.id == pid))
        found = result.scalar_one()
        assert found.name == "Test User"

        found.name = "Updated User"
        await s.commit()
        result = await s.execute(select(Person).where(Person.id == pid))
        assert result.scalar_one().name == "Updated User"

        await s.delete(found)
        await s.commit()
        result = await s.execute(select(Person).where(Person.id == pid))
        assert result.scalar_one_or_none() is None
        print("  CRUD: OK")

    await engine.dispose()


def test_face_engine():
    from app.services.face_engine import face_engine

    # Create a dummy image with a face-like pattern
    img = np.zeros((200, 200, 3), dtype=np.uint8)
    cv2.rectangle(img, (50, 40), (150, 170), (200, 180, 160), -1)  # skin-colored rect
    cv2.circle(img, (80, 80), 10, (50, 50, 50), -1)  # left eye
    cv2.circle(img, (120, 80), 10, (50, 50, 50), -1)  # right eye
    cv2.ellipse(img, (100, 130), (20, 10), 0, 0, 180, (50, 50, 50), -1)  # mouth

    # Test encoding
    encoding = face_engine.compute_encoding(img)
    assert encoding is not None
    assert encoding.shape == (128,)
    assert encoding.dtype == np.float32
    print("  Encoding: OK")

    # Test load + recognize
    fake_encoding = encoding.tobytes()
    face_engine.load_known_faces([(1, "Alice", fake_encoding)])
    assert len(face_engine._known_faces) == 1

    pid, name, sim = face_engine.recognize(img)
    assert name == "Alice"
    assert sim > 0.9
    print(f"  Recognition: OK (matched '{name}' @ {sim:.2f})")

    # Test with empty DB
    face_engine.load_known_faces([])
    pid, name, sim = face_engine.recognize(img)
    assert name == "Unknown"
    print("  Unknown detection: OK")

    # Test draw
    detections = [{
        "bbox": (50, 40, 150, 170),
        "name": "Alice",
        "similarity": 0.95,
        "emotion": "happy",
        "is_blacklisted": False,
    }]
    annotated = face_engine.draw_detections(img, detections)
    assert annotated.shape == img.shape
    print("  Draw detections: OK")


def test_emotion_engine():
    from app.services.emotion_engine import emotion_engine
    img = np.ones((64, 64, 3), dtype=np.uint8) * 150
    emotion, conf = emotion_engine.detect_emotion(img)
    assert emotion in ("angry", "disgust", "fear", "happy", "sad", "surprise", "neutral")
    assert 0.0 <= conf <= 1.0
    print(f"  Emotion: '{emotion}' ({conf})")


def test_camera_manager():
    from app.services.camera import CameraManager
    cam = CameraManager.__new__(CameraManager)
    cam._initialized = False
    cam.__init__()
    # Just test attributes exist (don't actually open camera)
    assert hasattr(cam, 'start')
    assert hasattr(cam, 'stop')
    assert hasattr(cam, 'get_frame')
    assert hasattr(cam, 'is_active')
    print("  Camera manager attributes: OK")


@pytest.mark.asyncio
async def test_routes():
    from httpx import AsyncClient, ASGITransport
    from app.main import app

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test", follow_redirects=True) as client:
        # Dashboard
        r = await client.get("/")
        assert r.status_code == 200
        assert "Vision ID" in r.text
        print(f"  GET /: {r.status_code} OK")

        # Identity page
        r = await client.get("/identity")
        assert r.status_code == 200
        assert "Identity Management" in r.text
        print(f"  GET /identity: {r.status_code} OK")

        # Attendance page
        r = await client.get("/attendance")
        assert r.status_code == 200
        print(f"  GET /attendance: {r.status_code} OK")

        # Security page
        r = await client.get("/security")
        assert r.status_code == 200
        print(f"  GET /security: {r.status_code} OK")

        # Emotions page
        r = await client.get("/emotions")
        assert r.status_code == 200
        print(f"  GET /emotions: {r.status_code} OK")

        # Analytics page
        r = await client.get("/analytics")
        assert r.status_code == 200
        print(f"  GET /analytics: {r.status_code} OK")

        # Settings page
        r = await client.get("/settings")
        assert r.status_code == 200
        print(f"  GET /settings: {r.status_code} OK")

        # Face search with no file should fail gracefully
        r = await client.post("/identity/search")
        assert r.status_code == 422  # validation error, no file
        print(f"  POST /identity/search (no file): {r.status_code} OK")

        # Test attendance views
        r = await client.get("/attendance?view=daily")
        assert r.status_code == 200
        assert "Attendance" in r.text
        print(f"  GET /attendance?view=daily: {r.status_code} OK")

        r = await client.get("/attendance?view=weekly")
        assert r.status_code == 200
        print(f"  GET /attendance?view=weekly: {r.status_code} OK")

        r = await client.get("/attendance?view=monthly")
        assert r.status_code == 200
        print(f"  GET /attendance?view=monthly: {r.status_code} OK")

        # Test export endpoints
        r = await client.get("/attendance/export/excel")
        assert r.status_code == 200
        assert "spreadsheet" in r.headers.get("content-type", "")
        print(f"  GET /attendance/export/excel: {r.status_code} OK")

        r = await client.get("/attendance/export/pdf")
        assert r.status_code == 200
        assert "pdf" in r.headers.get("content-type", "")
        print(f"  GET /attendance/export/pdf: {r.status_code} OK")

        # Test stats API
        r = await client.get("/api/stats")
        assert r.status_code == 200
        data = r.json()
        assert "today_count" in data
        assert "dominant_mood" in data
        print(f"  GET /api/stats: {r.status_code} OK")

        # Security filters
        r = await client.get("/security?filter_type=unknown&days=30")
        assert r.status_code == 200
        print(f"  GET /security?filter_type=unknown: {r.status_code} OK")

        # Emotions chart data
        r = await client.get("/emotions/api/chart-data?days=7")
        assert r.status_code == 200
        data = r.json()
        assert "labels" in data
        assert "datasets" in data
        print(f"  GET /emotions/api/chart-data: {r.status_code} OK")

        # Analytics chart APIs
        r = await client.get("/analytics/api/attendance-chart?days=30")
        assert r.status_code == 200
        print(f"  GET /analytics/api/attendance-chart: {r.status_code} OK")

        r = await client.get("/analytics/api/security-chart?days=30")
        assert r.status_code == 200
        print(f"  GET /analytics/api/security-chart: {r.status_code} OK")

        # Settings update
        r = await client.post("/settings/update", data={
            "camera_source": "0",
            "camera_width": "640",
            "camera_height": "480",
            "face_detection_confidence": "0.5",
            "face_recognition_threshold": "0.6",
            "class_start_time": "09:00",
            "class_late_cutoff": "09:15",
            "class_end_time": "17:00",
            "alert_on_unknown": "on",
        })
        assert r.status_code == 200  # follows redirect
        print(f"  POST /settings/update: OK (redirected)")


async def main():
    print("\n=== Vision ID Component Tests ===\n")

    print("[1] Database...")
    await test_database()
    print("    PASSED\n")

    print("[2] Face Engine...")
    test_face_engine()
    print("    PASSED\n")

    print("[3] Emotion Engine...")
    test_emotion_engine()
    print("    PASSED\n")

    print("[4] Camera Manager...")
    test_camera_manager()
    print("    PASSED\n")

    print("[5] HTTP Routes...")
    await test_routes()
    print("    PASSED\n")

    print("=== ALL TESTS PASSED ===\n")


if __name__ == "__main__":
    asyncio.run(main())
