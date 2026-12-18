"""Turn short typed messages into transactions.

Spending:    "12.50 nasi lemak", "nasi lemak 12.50", "rm12 grab", "-12 grab", "/spent 12 grab"
Cash spend:  "12 cash nasi lemak", "/cash 12 nasi lemak"
Income:      "+500 allowance", "/income 500 allowance", "+50 cash duit raya"
ATM:         "/atm 100", "atm 100", "withdraw 100"  (bank -> cash, not spending)
"""
import re
from dataclasses import dataclass

from . import categories

_AMOUNT = re.compile(r"(?<![\w.])(?:rm\s*)?(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d{1,2}))?(?![\w.])", re.I)
_INCOME_PREFIX = re.compile(r"^\s*(?:\+|/income\b|/in\b|income\b|in\b|got\b|received\b)\s*", re.I)
_SPEND_PREFIX = re.compile(r"^\s*(?:-|/spent\b|/spend\b|/out\b|spent\b|out\b)\s*", re.I)
_ATM_PREFIX = re.compile(r"^\s*(?:/atm\b|/withdraw\b|atm\b|withdraw\b|withdrew\b)\s*", re.I)
_CASH_PREFIX = re.compile(r"^\s*/cash\b\s*", re.I)
_CASH_WORD = re.compile(r"\b(?:cash|tunai)\b", re.I)


@dataclass
class Entry:
    kind: str  # "spending" | "income" | "withdrawal"
    amount: float
    note: str
    category: str
    method: str  # "Cash" | "Bank / QR"


def parse(text: str) -> Entry | None:
    if not text:
        return None
    text = re.sub(r"^(/\w+)@\w+", r"\1", text.strip())  # "/income@MyBot 500" -> "/income 500"
    kind, method = "spending", "Bank / QR"
    for prefix, k in ((_ATM_PREFIX, "withdrawal"), (_INCOME_PREFIX, "income"),
                      (_CASH_PREFIX, "cash"), (_SPEND_PREFIX, "spending")):
        m = prefix.match(text)
        if m:
            text = text[m.end():]
            if k == "cash":
                method = "Cash"
            else:
                kind = k
            break
    if _CASH_WORD.search(text):
        method = "Cash"
        text = _CASH_WORD.sub(" ", text)
    m = _AMOUNT.search(text)
    if not m:
        return None
    amount = float(m.group(1).replace(",", "") + "." + (m.group(2) or "0"))
    if amount <= 0:
        return None
    note = (text[: m.start()] + " " + text[m.end():]).strip(" -–:,")
    note = re.sub(r"\s+", " ", note).strip()
    if kind == "withdrawal":
        return Entry(kind, round(amount, 2), note or "ATM withdrawal", "ATM withdrawal", "Cash")
    return Entry(kind, round(amount, 2), note, categories.guess(kind, note), method)
