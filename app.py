from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session
from database import SessionLocal, engine
import uuid
from pydantic import BaseModel


@asynccontextmanager
async def lifespan(app: FastAPI):
    with engine.begin() as conn:
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS sessions (
                id TEXT PRIMARY KEY,
                created_at TIMESTAMP NOT NULL DEFAULT NOW()
            )
        """))
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                session_id TEXT NOT NULL REFERENCES sessions(id)
            )
        """))
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS preferences (
                id SERIAL PRIMARY KEY,
                user_id TEXT NOT NULL REFERENCES users(id),
                date DATE NOT NULL,
                place TEXT NOT NULL
            )
        """))
    yield


app = FastAPI(lifespan=lifespan)

# CORS - no credentials are used (no cookies/auth headers), so a wildcard
# origin is fine and lets the frontend be hosted anywhere (e.g. GitHub Pages).
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


class JoinRequest(BaseModel):
    name: str
    session_id: str


class PreferenceRequest(BaseModel):
    user_id: str
    dates: list[str]
    places: list[str]


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# Home
@app.get("/")
def home():
    return {"message": "Running \U0001F680"}


# CREATE SESSION (1 link)
@app.post("/create-session")
def create_session(db: Session = Depends(get_db)):
    session_id = str(uuid.uuid4())

    db.execute(
        text("INSERT INTO sessions (id) VALUES (:id)"),
        {"id": session_id}
    )
    db.commit()

    return {"session_id": session_id}


# JOIN SESSION
@app.post("/join")
def join(req: JoinRequest, db: Session = Depends(get_db)):
    if not req.name.strip():
        raise HTTPException(status_code=400, detail="Name is required")

    session_exists = db.execute(
        text("SELECT 1 FROM sessions WHERE id = :id"),
        {"id": req.session_id}
    ).fetchone()

    if not session_exists:
        raise HTTPException(status_code=404, detail="Trip not found")

    user_id = str(uuid.uuid4())

    db.execute(
        text("INSERT INTO users (id, name, session_id) VALUES (:id, :name, :session_id)"),
        {"id": user_id, "name": req.name.strip(), "session_id": req.session_id}
    )
    db.commit()

    return {"user_id": user_id, "name": req.name.strip()}


# LIST MEMBERS
@app.get("/members/{session_id}")
def members(session_id: str, db: Session = Depends(get_db)):
    rows = db.execute(
        text("SELECT name FROM users WHERE session_id = :session_id"),
        {"session_id": session_id}
    ).fetchall()

    return [r[0] for r in rows]


# ADD PREFERENCES (replaces any previous preferences from this user)
@app.post("/add-preference")
def add_preference(req: PreferenceRequest, db: Session = Depends(get_db)):
    user_exists = db.execute(
        text("SELECT 1 FROM users WHERE id = :id"),
        {"id": req.user_id}
    ).fetchone()

    if not user_exists:
        raise HTTPException(status_code=404, detail="User not found")

    if not req.dates or not req.places:
        raise HTTPException(status_code=400, detail="Pick at least one date and one place")

    db.execute(
        text("DELETE FROM preferences WHERE user_id = :user_id"),
        {"user_id": req.user_id}
    )

    for date in req.dates:
        for place in req.places:
            db.execute(
                text("""
                INSERT INTO preferences (user_id, date, place)
                VALUES (:user_id, :date, :place)
                """),
                {"user_id": req.user_id, "date": date, "place": place}
            )

    db.commit()
    return {"message": "Saved"}


# GET BEST PLAN
@app.get("/best-plan/{session_id}")
def best_plan(session_id: str, db: Session = Depends(get_db)):
    result = db.execute(
        text("""
        SELECT place, date, COUNT(DISTINCT p.user_id) as people
        FROM preferences p
        JOIN users u ON p.user_id = u.id
        WHERE u.session_id = :session_id
        GROUP BY place, date
        ORDER BY people DESC, date ASC
        LIMIT 1
        """),
        {"session_id": session_id}
    ).fetchone()

    return {
        "place": result[0] if result else None,
        "date": str(result[1]) if result else None,
        "people": result[2] if result else 0
    }


# GROUP INSIGHTS - how many distinct people picked each place
@app.get("/insights/{session_id}")
def insights(session_id: str, db: Session = Depends(get_db)):
    data = db.execute(
        text("""
        SELECT place, COUNT(DISTINCT p.user_id) as count
        FROM preferences p
        JOIN users u ON p.user_id = u.id
        WHERE u.session_id = :session_id
        GROUP BY place
        ORDER BY count DESC
        """),
        {"session_id": session_id}
    ).fetchall()

    return [{"place": d[0], "count": d[1]} for d in data]
