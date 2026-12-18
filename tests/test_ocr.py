import os
import shutil
import subprocess
import sys

import pytest

from budgetbot import ocr

FIX = os.path.join(os.path.dirname(__file__), "fixtures")


def test_maybank_text():
    text = """Maybank
Payment Successful
RM 12.50
Merchant name
KEDAI MAKAN AH SENG
Transaction type
DuitNow QR
Reference ID
MB20261218123456789
Date & time
18 Dec 2026, 12:34 PM
From account
Savings Account-i 1234"""
    r = ocr.parse_text(text)
    assert (r.amount, r.merchant, r.date, r.time, r.reference, r.method, r.kind, r.category) == (
        12.5, "Kedai Makan Ah Seng", "2026-12-18", "12:34", "MB20261218123456789", "Bank / QR", "spending",
        "Food & Drinks")


def test_transfer_to_person_and_income():
    r = ocr.parse_text("Maybank\nTransfer Successful\nAmount\nRM 25.00\nRecipient name\nALI BIN ABU\n1 Jan 2026")
    assert (r.amount, r.merchant, r.category, r.kind) == (25.0, "Ali Bin Abu", "Transfers", "spending")
    r = ocr.parse_text("Maybank\nYou received\nRM 300.00\nReceived from\nMOM\n02/12/2026")
    assert (r.amount, r.kind, r.date) == (300.0, "income", "2026-12-02")


def test_paper_total_not_cash_or_subtotal():
    text = """99 SPEEDMART SDN BHD
DATE: 17/12/2026 TIME: 19:05
MILO 1KG 1 21.90
SUBTOTAL 44.00
ROUNDING 0.00
TOTAL 44.00
CASH 50.00
CHANGE 6.00"""
    r = ocr.parse_text(text)
    assert (r.amount, r.merchant, r.method, r.category) == (44.0, "99 Speedmart Sdn Bhd", "Cash", "Groceries")


def test_card_receipt():
    r = ocr.parse_text("UNIQLO KLCC\n12-11-26 15:02\nGRAND TOTAL RM 89.90\nVISA ****1234\nAPPROVAL CODE 123")
    assert (r.amount, r.method, r.category, r.date) == (89.9, "Card", "Shopping", "2026-11-12")


@pytest.mark.skipif(shutil.which("tesseract") is None, reason="tesseract not installed")
@pytest.mark.parametrize("name,amount,merchant", [
    ("maybank.png", 12.5, "Kedai Makan Ah Seng"),
    ("maybank_dark.png", 12.5, "Kedai Makan Ah Seng"),
    ("paper.jpg", 44.0, "99 Speedmart Sdn Bhd"),
    ("bank.pdf", 25.0, "Ali Bin Abu"),
    ("scan.pdf", 44.0, "99 Speedmart Sdn Bhd"),
])
def test_ocr_files(name, amount, merchant):
    if not os.path.exists(os.path.join(FIX, "scan.pdf")):
        os.makedirs(FIX, exist_ok=True)
        subprocess.run([sys.executable, os.path.join(os.path.dirname(__file__), "make_fixtures.py"), FIX], check=True)
    media_type = "application/pdf" if name.endswith(".pdf") else "image/jpeg"
    with open(os.path.join(FIX, name), "rb") as f:
        r = ocr.read(f.read(), media_type)
    assert (r.amount, r.merchant) == (amount, merchant)
