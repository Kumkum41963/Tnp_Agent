from fastapi import Depends, FastAPI
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.api import forms_router, intake_router
from backend.database import get_db

app = FastAPI(title="TNP-DB Auto Agent")


@app.get("/health")
def health_check(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "ok"}

app.include_router(intake_router)
app.include_router(forms_router)