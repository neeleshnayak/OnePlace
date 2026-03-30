from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from database import SessionLocal
import uuid
from pydantic import BaseModel
import os

app = FastAPI()

class PreferenceRequest(BaseModel):
    user_id: str
    dates: list[str]
    places: list[str]





# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Home
@app.get("/")
def home():
    return {"message": "Running 🚀"}


# CREATE SESSION (1 link)
@app.post("/create-session")
def create_session():
    db = SessionLocal()
    session_id = str(uuid.uuid4())

    db.execute(
        text("INSERT INTO sessions (id) VALUES (:id)"),
        {"id": session_id}
    )
    db.commit()

    return {
        "session_id": session_id,
        "link": f"http://localhost:3000?session_id={session_id}"
    }


# JOIN SESSION
@app.post("/join")
def join(name: str, session_id: str):
    db = SessionLocal()
    user_id = str(uuid.uuid4())

    db.execute(
        text("INSERT INTO users (id, name, session_id) VALUES (:id, :name, :session_id)"),
        {"id": user_id, "name": name, "session_id": session_id}
    )
    db.commit()

    return {"user_id": user_id}


# ADD PREFERENCES
@app.post("/add-preference")
@app.post("/add-preference")
def add_preference(req: PreferenceRequest):
    db = SessionLocal()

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
def best_plan(session_id: str):
    db = SessionLocal()

    result = db.execute(
        text("""
        SELECT place, date, COUNT(*) as people
        FROM preferences p
        JOIN users u ON p.user_id = u.id
        WHERE u.session_id = :session_id
        GROUP BY place, date
        ORDER BY people DESC
        LIMIT 1
        """),
        {"session_id": session_id}
    ).fetchone()

    return {
        "place": result[0] if result else None,
        "date": str(result[1]) if result else None,
        "people": result[2] if result else 0
    }


# GROUP INSIGHTS (🔥 important)
@app.get("/insights/{session_id}")
def insights(session_id: str):
    db = SessionLocal()

    data = db.execute(
        text("""
        SELECT place, COUNT(*) as count
        FROM preferences p
        JOIN users u ON p.user_id = u.id
        WHERE u.session_id = :session_id
        GROUP BY place
        ORDER BY count DESC
        """),
        {"session_id": session_id}
    ).fetchall()

    return [{"place": d[0], "count": d[1]} for d in data]