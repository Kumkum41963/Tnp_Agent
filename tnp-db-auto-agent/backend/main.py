from fastapi import Depends, FastAPI
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.database.db import get_db
from backend.api.intake import router as intake_router
from backend.api.forms import router as forms_router

app = FastAPI(title="TNP-DB Auto Agent")


@app.get("/health")
def health_check(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "ok"}

app.include_router(intake_router)
app.include_router(forms_router)