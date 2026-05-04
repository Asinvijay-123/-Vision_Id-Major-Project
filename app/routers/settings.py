import app.config as config
from fastapi import APIRouter, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from app.services.camera import CameraManager

router = APIRouter(prefix="/settings", tags=["settings"])
templates = Jinja2Templates(directory="app/templates")


@router.get("/", response_class=HTMLResponse)
async def settings_page(request: Request):
    camera = CameraManager()
    settings = {
        "camera_source": config.CAMERA_SOURCE,
        "camera_width": config.CAMERA_WIDTH,
        "camera_height": config.CAMERA_HEIGHT,
        "face_detection_confidence": config.FACE_DETECTION_CONFIDENCE,
        "face_recognition_threshold": config.FACE_RECOGNITION_THRESHOLD,
        "class_start_time": config.CLASS_START_TIME,
        "class_late_cutoff": config.CLASS_LATE_CUTOFF,
        "class_end_time": config.CLASS_END_TIME,
        "alert_on_unknown": config.ALERT_ON_UNKNOWN,
        "alert_on_blacklisted": config.ALERT_ON_BLACKLISTED,
        "save_stranger_snapshots": config.SAVE_STRANGER_SNAPSHOTS,
        "camera_active": camera.is_active,
    }
    return templates.TemplateResponse(request, "settings.html", {"settings": settings})


@router.post("/update")
async def update_settings(
    request: Request,
    camera_source: str = Form("0"),
    camera_width: int = Form(640),
    camera_height: int = Form(480),
    face_detection_confidence: float = Form(0.5),
    face_recognition_threshold: float = Form(0.6),
    class_start_time: str = Form("09:00"),
    class_late_cutoff: str = Form("09:15"),
    class_end_time: str = Form("17:00"),
    alert_on_unknown: str = Form(None),
    alert_on_blacklisted: str = Form(None),
    save_stranger_snapshots: str = Form(None),
):
    # Update runtime config
    try:
        config.CAMERA_SOURCE = int(camera_source)
    except ValueError:
        config.CAMERA_SOURCE = camera_source  # IP camera URL

    config.CAMERA_WIDTH = camera_width
    config.CAMERA_HEIGHT = camera_height
    config.FACE_DETECTION_CONFIDENCE = face_detection_confidence
    config.FACE_RECOGNITION_THRESHOLD = face_recognition_threshold
    config.CLASS_START_TIME = class_start_time
    config.CLASS_LATE_CUTOFF = class_late_cutoff
    config.CLASS_END_TIME = class_end_time
    config.ALERT_ON_UNKNOWN = alert_on_unknown == "on"
    config.ALERT_ON_BLACKLISTED = alert_on_blacklisted == "on"
    config.SAVE_STRANGER_SNAPSHOTS = save_stranger_snapshots == "on"

    return RedirectResponse(url="/settings?saved=1", status_code=303)


@router.post("/camera/restart")
async def restart_camera():
    camera = CameraManager()
    camera.stop()
    camera.start(config.CAMERA_SOURCE)
    return RedirectResponse(url="/settings?cam_restarted=1", status_code=303)
