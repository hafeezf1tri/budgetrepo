"""Free, local receipt reading with Tesseract OCR.

Bank-app screenshots (Maybank MAE share receipt, DuitNow QR, TNG...) are clean and read reliably.
Paper receipt photos are best effort: the bot always shows what it read and lets you fix it.
"""
import io
import re
from dataclasses import dataclass, field
from datetime import datetime

import pypdfium2 as pdfium
import pytesseract
from PIL import Image, ImageOps, ImageStat

from . import categories, config

SUPPORTED = {"image/jpeg", "image/png", "image/webp", "application/pdf"}

MONTHS = {m.lower(): i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
MONTHS.update({"mac": 3, "mei": 5, "ogos": 8, "okt": 10, "dis": 12, "sept": 9})

NUM = r"(\d{1,3}(?:,\d{3})+|\d+)[.,](\d{2})(?!\d)"
RM_AMOUNT = re.compile(r"RM\s*:?\s*" + NUM, re.I)
ANY_AMOUNT = re.compile(r"(?<![\d.,])" + NUM)

# Lines that name the real total on a paper receipt, best first.
TOTAL_WORDS = [r"grand\s*total", r"total\s*(?:amount|due|payable|rm)?", r"jumlah(?:\s*besar)?", r"amount\s*due",
               r"nett?\s*total", r"net\s*amount", r"to\s*pay", r"amount"]
NOT_TOTAL = re.compile(r"sub\s*-?\s*total|tender|change|baki|cash\s*(?:paid|received)|round|tax|sst|gst|"
                       r"discount|saving|qty|item|point", re.I)

LABELS_AFTER = {
    "merchant": re.compile(r"^(?:merchant(?:\s*name)?|recipient(?:'s)?(?:\s*name)?|beneficiary(?:\s*name)?|"
                           r"pay(?:ment)?\s*to|paid\s*to|transfer(?:red)?\s*to|to(?=\s*:)|received\s*from|from(?=\s*:)|"
                           r"sender(?:\s*name)?)\b\s*[:\-]?\s*(.*)$", re.I),
    "reference": re.compile(r"^(?:reference(?:\s*(?:id|no\.?|number))?|ref(?:erence)?\.?\s*(?:id|no\.?)?|"
                            r"transaction\s*(?:id|no\.?|ref(?:erence)?)|txn\s*id|receipt\s*no\.?|invoice\s*no\.?)"
                            r"\s*[:\-#]?\s*(.*)$", re.I),
}
BANK_HINTS = re.compile(r"maybank|\bmae\b|duitnow|transfer|successful|cimb|rhb|public\s*bank|bank\s*islam|"
                        r"hong\s*leong|ambank|bsn|\bgxbank|\baeon\s*bank|boost\s*bank|instant\s*transfer|ibg", re.I)
EWALLET_HINTS = re.compile(r"touch\s*['’]?\s*n\s*go|tng|grabpay|shopeepay|boost|bigpay|setel", re.I)
CARD_HINTS = re.compile(r"\bvisa\b|master\s*card|debit\s*card|credit\s*card|card\s*no|\bcard\b|approval\s*code|"
                        r"\bmydebit\b|contactless|\bpaywave\b", re.I)
CASH_HINTS = re.compile(r"\bcash\b|tunai|tender", re.I)
INCOME_HINTS = re.compile(r"received\s*from|money\s*in|incoming|credited|you\s*received|has\s*been\s*received", re.I)


@dataclass
class Reading:
    amount: float | None = None
    merchant: str = ""
    date: str = ""
    time: str = ""
    reference: str = ""
    method: str = "Cash"
    kind: str = "spending"
    category: str = "Other"
    is_bank: bool = False
    text: str = field(default="", repr=False)


def _num(whole: str, cents: str) -> float:
    return float(whole.replace(",", "") + "." + cents)


def _prepare(image: Image.Image) -> list[Image.Image]:
    img = ImageOps.exif_transpose(image).convert("L")
    if img.width < 1000:  # small photos/screenshots read better a bit larger
        scale = 1000 / img.width
        img = img.resize((1000, int(img.height * scale)), Image.LANCZOS)
    if img.width > 2000:
        scale = 2000 / img.width
        img = img.resize((2000, int(img.height * scale)), Image.LANCZOS)
    img = ImageOps.autocontrast(img)
    # Dark-mode screenshots: flip to dark text on light background.
    if ImageStat.Stat(img).mean[0] < 110:
        img = ImageOps.invert(img)
    bw = img.point(lambda p: 255 if p > 150 else 0)
    return [img, bw]


def ocr_variants(data: bytes):
    image = Image.open(io.BytesIO(data))
    # psm 6 keeps receipt rows together ("TOTAL ..... 44.00"); psm 4 copes better with app layouts.
    for variant in _prepare(image):
        for psm in (6, 4):
            yield pytesseract.image_to_string(variant, config=f"--psm {psm}")


def find_amount(lines: list[str], is_bank: bool) -> float | None:
    if is_bank:
        # Screenshots: an "Amount" line or the first big "RM x.xx" is the payment.
        for i, line in enumerate(lines):
            if re.search(r"\bamount\b|\bjumlah\b", line, re.I) and not NOT_TOTAL.search(line):
                for cand in (line, *lines[i + 1:i + 3]):
                    m = RM_AMOUNT.search(cand) or ANY_AMOUNT.search(cand)
                    if m:
                        return _num(*m.groups())
        m = next((RM_AMOUNT.search(l) for l in lines if RM_AMOUNT.search(l)), None)
        if m:
            return _num(*m.groups())
    # Paper receipts: look for the TOTAL line, best keyword first.
    for word in TOTAL_WORDS:
        pat = re.compile(r"\b" + word + r"\b", re.I)
        for i, line in enumerate(lines):
            if pat.search(line) and not NOT_TOTAL.search(line):
                for cand in (line, *lines[i + 1:i + 2]):
                    found = ANY_AMOUNT.findall(cand)
                    if found:
                        return _num(*found[-1])
    # Last resort: the biggest RM amount, or the biggest money-looking number.
    found = RM_AMOUNT.findall("\n".join(lines)) or ANY_AMOUNT.findall("\n".join(lines))
    values = [_num(*f) for f in found]
    return max(values) if values else None


def find_date(text: str) -> tuple[str, str]:
    date = ""
    patterns = [
        (r"(\d{4})-(\d{1,2})-(\d{1,2})", lambda m: (int(m[1]), int(m[2]), int(m[3]))),
        (r"(\d{1,2})\s*([A-Za-z]{3,5})\w*[\s,]+(\d{4})", lambda m: (int(m[3]), MONTHS.get(m[2].lower()[:4]) or MONTHS.get(m[2].lower()[:3]), int(m[1]))),
        (r"(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})", lambda m: (int(m[3]), int(m[2]), int(m[1]))),
        (r"(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{2})(?!\d)", lambda m: (2000 + int(m[3]), int(m[2]), int(m[1]))),
    ]
    for pat, conv in patterns:
        for m in re.finditer(pat, text):
            try:
                y, mo, d = conv(m)
                dt = datetime(y, mo, d)
            except (TypeError, ValueError):
                continue
            if 2000 <= y <= config.now().year + 1:
                date = dt.strftime("%Y-%m-%d")
                break
        if date:
            break
    time = ""
    m = re.search(r"(\d{1,2}):(\d{2})(?::\d{2})?\s*([AaPp]\.?[Mm]\.?)?", text)
    if m:
        h, mi = int(m[1]), int(m[2])
        ampm = (m[3] or "").lower().replace(".", "")
        if ampm == "pm" and h < 12:
            h += 12
        if ampm == "am" and h == 12:
            h = 0
        if h < 24 and mi < 60:
            time = f"{h:02d}:{mi:02d}"
    return date, time


def _label_value(lines: list[str], key: str) -> str:
    pat = LABELS_AFTER[key]
    for i, line in enumerate(lines):
        m = pat.match(line.strip())
        if m:
            value = m.group(1).strip(" :-")
            if not value and i + 1 < len(lines):
                value = lines[i + 1].strip()
            if value and not RM_AMOUNT.search(value):
                return value
    return ""


def _clean_merchant(s: str) -> str:
    s = re.sub(r"[^\w&'.,()@/\- ]", "", s).strip(" .,-")
    s = re.sub(r"\s+", " ", s)
    return s.title() if s.isupper() else s


def parse_text(text: str) -> Reading:
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    r = Reading(text=text)
    r.is_bank = bool(BANK_HINTS.search(text))
    r.amount = find_amount(lines, r.is_bank)
    r.date, r.time = find_date(text)
    if INCOME_HINTS.search(text):
        r.kind = "income"
    merchant = _label_value(lines, "merchant")
    if not merchant and not r.is_bank:
        # Paper receipts: the shop name is usually the first line with real words.
        merchant = next((l for l in lines[:5] if len(re.findall(r"[A-Za-z]", l)) >= 4), "")
    r.merchant = _clean_merchant(merchant)[:60]
    ref = _label_value(lines, "reference")
    m = re.search(r"[A-Za-z0-9\-]{6,}", ref)
    r.reference = m.group(0) if m else ""
    if r.is_bank:
        r.method = "Bank / QR"
    elif EWALLET_HINTS.search(text):
        r.method = "E-wallet"
    elif CARD_HINTS.search(text):
        r.method = "Card"
    elif CASH_HINTS.search(text):
        r.method = "Cash"
    if EWALLET_HINTS.search(text) and not re.search(r"maybank|\bmae\b", text, re.I):
        r.method = "E-wallet"
    r.category = categories.guess(r.kind, r.merchant if r.kind == "spending" else text)
    if r.category == "Other" and r.is_bank and re.search(r"transfer", text, re.I) and not re.search(r"\bQR\b", text):
        r.category = "Transfers"
    return r


def pdf_texts(data: bytes):
    """Bank PDFs carry real text: use it directly. Scanned PDFs: render page 1 and OCR it."""
    pdf = pdfium.PdfDocument(data)
    try:
        page = pdf[0]
        text = page.get_textpage().get_text_range()
        if text.strip():
            yield text
        png = io.BytesIO()
        page.render(scale=200 / 72).to_pil().save(png, format="PNG")
    finally:
        pdf.close()
    yield from ocr_variants(png.getvalue())


def read(data: bytes, media_type: str = "image/jpeg") -> Reading:
    """Read a receipt image or PDF; keep the first reading that finds an amount."""
    best = None
    texts = pdf_texts(data) if media_type == "application/pdf" else ocr_variants(data)
    for text in texts:
        reading = parse_text(text)
        if reading.amount:
            return reading
        if best is None or len(text) > len(best.text):
            best = reading
    return best or Reading()
