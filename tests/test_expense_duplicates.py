from app.database import SessionLocal
from app.services.expense_service import detect_duplicate_bill


def test_duplicate_bill_detection():
    db = SessionLocal()
    try:
        duplicate = detect_duplicate_bill(
            db,
            vendor_id="V-002",
            bill_reference="BILL-2504-9791",
        )
        assert duplicate is True
    finally:
        db.close()


def test_duplicate_bill_reference_case_insensitive():
    db = SessionLocal()
    try:
        duplicate = detect_duplicate_bill(
            db,
            vendor_id="V-002",
            bill_reference=" bill-2504-9791 ",
        )
        assert duplicate is True
    finally:
        db.close()