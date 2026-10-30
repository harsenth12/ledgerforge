from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.services.invoice_service import receivables_list

router = APIRouter(prefix="/invoices", tags=["invoices"])


@router.get("/receivables")
def get_receivables(db: Session = Depends(get_db)):
    try:
        return receivables_list(db)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))