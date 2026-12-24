import logging

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from . import config
from .database import get_db
from .routers import auth, coordinator, eligibility, groups, marking, marks, milestones, panels, proposals, projects, public

logging.basicConfig(level=logging.INFO, format="%(levelname)s  %(message)s")
if config.JWT_SECRET_IS_RANDOM:
    logging.getLogger("fyp").warning("JWT_SECRET is not set. Using a random one; logins reset on every restart.")

app = FastAPI(title="FYP Management System API", version="0.1.0",
              description="Step 6: login, sign-up, coordinator approval and staff invites.")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[config.FRONTEND_URL, "http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True, allow_methods=["*"], allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(public.router)
app.include_router(coordinator.router)
app.include_router(marking.router)
app.include_router(projects.industry)
app.include_router(projects.coordinator)
app.include_router(projects.student)
app.include_router(eligibility.student)
app.include_router(eligibility.coordinator)
app.include_router(groups.student)
app.include_router(groups.supervisor)
app.include_router(groups.coordinator)
app.include_router(panels.coordinator)
app.include_router(panels.panel_view)
app.include_router(milestones.coordinator)
app.include_router(milestones.student)
app.include_router(milestones.supervisor)
app.include_router(proposals.student)
app.include_router(proposals.coordinator)
app.include_router(marks.panel)
app.include_router(marks.supervisor)
app.include_router(marks.coordinator)
app.include_router(marks.student)


@app.get("/health", tags=["Health"])
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": config.DB_NAME}
