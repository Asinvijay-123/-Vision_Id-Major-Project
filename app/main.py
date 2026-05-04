from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select
from app.database import init_db, async_session
from app.services.camera import camera
from app.services.face_engine import face_engine
from app.models.person import Person
from app.routers import dashboard, identity, attendance, security, emotions, analytics, settings


async def load_known_faces():
    """Load all registered face encodings into the face engine."""
    async with async_session() as session:
        result = await session.execute(select(Person))
        persons = result.scalars().all()
        faces = [(p.id, p.name, p.encoding) for p in persons]
        face_engine.load_known_faces(faces)
        print(f"[INFO] Loaded {len(faces)} known face(s)")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    await init_db()
    try:
        camera.start()
    except RuntimeError as e:
        print(f"[WARN] Camera not available at startup: {e}")
    await load_known_faces()
    yield
    # Shutdown
    camera.stop()


app = FastAPI(title="Vision ID", version="1.0.0", lifespan=lifespan)

# Mount static files
app.mount("/static", StaticFiles(directory="static"), name="static")

# Include routers
app.include_router(dashboard.router)
app.include_router(identity.router)
app.include_router(attendance.router)
app.include_router(security.router)
app.include_router(emotions.router)
app.include_router(analytics.router)
app.include_router(settings.router)
