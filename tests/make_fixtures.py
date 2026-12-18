"""Render fake receipts for tests (no real data)."""
import sys
from PIL import Image, ImageDraw, ImageFont, ImageFilter

out = sys.argv[1]
F = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FB = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FM = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"


def bank(name, dark=False):
    bg, fg, sub = ((24, 24, 28), (240, 240, 240), (170, 170, 170)) if dark else ((255, 255, 255), (20, 20, 20), (110, 110, 110))
    img = Image.new("RGB", (720, 1400), bg)
    d = ImageDraw.Draw(img)
    y = 80
    def t(text, size=30, font=F, color=fg, x=60):
        nonlocal y
        d.text((x, y), text, font=ImageFont.truetype(font, size), fill=color)
        y += int(size * 1.9)
    t("Maybank", 40, FB)
    t("Payment Successful", 34, FB)
    t("RM 12.50", 64, FB)
    t("Merchant name", 26, color=sub)
    t("KEDAI MAKAN AH SENG", 30)
    t("Transaction type", 26, color=sub)
    t("DuitNow QR", 30)
    t("Reference ID", 26, color=sub)
    t("MB20261218123456789", 30)
    t("Date & time", 26, color=sub)
    t("18 Dec 2026, 12:34 PM", 30)
    t("From account", 26, color=sub)
    t("Savings Account-i 1234", 30)
    img.save(f"{out}/{name}.png")


def paper():
    img = Image.new("RGB", (560, 1000), (245, 242, 230))
    d = ImageDraw.Draw(img)
    f = ImageFont.truetype(FM, 22)
    rows = ["     99 SPEEDMART SDN BHD", "   NO 12 JALAN BUNGA RAYA", "      TEL 03-1234 5678", "",
            "DATE: 17/12/2026   TIME: 19:05", "RECEIPT NO: 000123456", "-" * 34,
            "MILO 1KG              1   21.90", "ROTI GARDENIA          2    7.60", "TELUR GRED A 30        1   14.50",
            "-" * 34, "SUBTOTAL                   44.00", "ROUNDING                    0.00", "TOTAL                      44.00",
            "CASH                       50.00", "CHANGE                      6.00", "", "      THANK YOU, COME AGAIN"]
    for i, r in enumerate(rows):
        d.text((20, 30 + i * 40), r, font=f, fill=(30, 30, 30))
    img = img.rotate(2, expand=True, fillcolor=(90, 90, 90)).filter(ImageFilter.GaussianBlur(0.8))
    img.convert("RGB").save(f"{out}/paper.jpg", quality=70)


bank("maybank")
bank("maybank_dark", dark=True)
paper()
