import os
import cv2
import numpy as np
from fastapi import APIRouter, Request, UploadFile, File, Form
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select

from app.database import async_session
from app.models.person import Person
from app.services.camera import camera
from app.services.face_engine import face_engine
from app.config import UPLOADS_DIR

router = APIRouter(prefix="/identity", tags=["identity"])
templates = Jinja2Templates(directory="app/templates")


async def _reload_known_faces():
    """Reload all known face encodings into the face engine."""
    async with async_session() as session:
        result = await session.execute(select(Person))
        persons = result.scalars().all()
        faces = [(p.id, p.name, p.encoding) for p in persons]
        face_engine.load_known_faces(faces)


@router.get("/", response_class=HTMLResponse)
async def identity_page(request: Request):
    async with async_session() as session:
        result = await session.execute(select(Person).order_by(Person.created_at.desc()))
        persons = result.scalars().all()
    return templates.TemplateResponse(request, "identity.html", {
        "persons": persons,
    })


@router.post("/register")
async def register_person(name: str = Form(...)):
    """Capture 30 photos from webcam, compute average encoding, save person."""
    if not camera.is_active:
        return JSONResponse({"error": "Camera is not active"}, status_code=400)

    # Create person directory
    person_dir = UPLOADS_DIR / name.replace(" ", "_").lower()
    person_dir.mkdir(parents=True, exist_ok=True)

    encodings = []
    photos_saved = 0
    primary_photo = None
    attempts = 0
    max_attempts = 150  # safety limit

    while photos_saved < 30 and attempts < max_attempts:
        attempts += 1
        frame = camera.get_frame()
        if frame is None:
            continue

        faces = face_engine.detect_faces(frame)
        if len(faces) != 1:
            # Need exactly one face in frame
            continue

        face = faces[0]
        crop = face["crop"]
        encoding = face_engine.compute_encoding(crop)
        if encoding is None:
            continue

        encodings.append(encoding)

        # Save photo
        photo_filename = f"{photos_saved:03d}.jpg"
        photo_path = person_dir / photo_filename
        cv2.imwrite(str(photo_path), crop)

        if photos_saved == 0:
            # Save a full-frame photo as primary
            primary_filename = "primary.jpg"
            primary_path = person_dir / primary_filename
            cv2.imwrite(str(primary_path), frame)
            primary_photo = f"static/uploads/{name.replace(' ', '_').lower()}/primary.jpg"

        photos_saved += 1

    if photos_saved < 5:
        return JSONResponse(
            {"error": f"Only captured {photos_saved} photos. Need at least 5. Try again with better lighting."},
            status_code=400,
        )

    # Average encoding
    avg_encoding = np.mean(encodings, axis=0).astype(np.float32)
    encoding_bytes = avg_encoding.tobytes()

    # Save to DB
    async with async_session() as session:
        person = Person(
            name=name,
            photo_path=primary_photo,
            encoding=encoding_bytes,
            is_blacklisted=False,
        )
        session.add(person)
        await session.commit()

    # Reload known faces
    await _reload_known_faces()

    return JSONResponse({
        "success": True,
        "name": name,
        "photos_captured": photos_saved,
    })


@router.post("/update/{person_id}")
async def update_person(person_id: int, name: str = Form(...)):
    async with async_session() as session:
        result = await session.execute(select(Person).where(Person.id == person_id))
        person = result.scalar_one_or_none()
        if not person:
            return JSONResponse({"error": "Person not found"}, status_code=404)
        person.name = name
        await session.commit()

    await _reload_known_faces()
    return RedirectResponse(url="/identity", status_code=303)


@router.post("/delete/{person_id}")
async def delete_person(person_id: int):
    async with async_session() as session:
        result = await session.execute(select(Person).where(Person.id == person_id))
        person = result.scalar_one_or_none()
        if not person:
            return JSONResponse({"error": "Person not found"}, status_code=404)

        # Delete photo directory
        if person.photo_path:
            person_dir = UPLOADS_DIR / person.name.replace(" ", "_").lower()
            if person_dir.exists():
                import shutil
                shutil.rmtree(str(person_dir), ignore_errors=True)

        await session.delete(person)
        await session.commit()

    await _reload_known_faces()
    return RedirectResponse(url="/identity", status_code=303)


@router.post("/toggle-blacklist/{person_id}")
async def toggle_blacklist(person_id: int):
    async with async_session() as session:
        result = await session.execute(select(Person).where(Person.id == person_id))
        person = result.scalar_one_or_none()
        if not person:
            return JSONResponse({"error": "Person not found"}, status_code=404)
        person.is_blacklisted = not person.is_blacklisted
        await session.commit()

    await _reload_known_faces()
    return RedirectResponse(url="/identity", status_code=303)


@router.post("/search")
async def search_face(file: UploadFile = File(...)):
    """Upload a photo and find who it matches."""
    contents = await file.read()
    np_arr = np.frombuffer(contents, np.uint8)
    img = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)

    if img is None:
        return JSONResponse({"error": "Invalid image"}, status_code=400)

    faces = face_engine.detect_faces(img)
    if not faces:
        return JSONResponse({"error": "No face detected in uploaded image"}, status_code=400)

    # Use the largest face
    largest = max(faces, key=lambda f: (f["bbox"][2] - f["bbox"][0]) * (f["bbox"][3] - f["bbox"][1]))
    person_id, name, similarity = face_engine.recognize(largest["crop"])

    return JSONResponse({
        "found": person_id is not None,
        "person_id": person_id,
        "name": name,
        "similarity": round(similarity * 100, 1),
    })
