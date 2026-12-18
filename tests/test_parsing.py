import pytest

from budgetbot.parsing import parse


@pytest.mark.parametrize("text,kind,amount,note,category,method", [
    ("12.50 nasi lemak", "spending", 12.5, "nasi lemak", "Food & Drinks", "Bank / QR"),
    ("nasi lemak 12.50", "spending", 12.5, "nasi lemak", "Food & Drinks", "Bank / QR"),
    ("rm12 grab", "spending", 12.0, "grab", "Transport", "Bank / QR"),
    ("RM 8.9 kopi", "spending", 8.9, "kopi", "Food & Drinks", "Bank / QR"),
    ("-30 shopee", "spending", 30.0, "shopee", "Shopping", "Bank / QR"),
    ("/spent 4 parking", "spending", 4.0, "parking", "Transport", "Bank / QR"),
    ("12 cash teh tarik", "spending", 12.0, "teh tarik", "Food & Drinks", "Cash"),
    ("/cash 5 parking", "spending", 5.0, "parking", "Transport", "Cash"),
    ("+500 allowance", "income", 500.0, "allowance", "Allowance", "Bank / QR"),
    ("/income 1,200 gaji part time", "income", 1200.0, "gaji part time", "Part-time / Salary", "Bank / QR"),
    ("/income@MyBudgetBot 300 duit raya", "income", 300.0, "duit raya", "Gift", "Bank / QR"),
    ("+50 cash angpau", "income", 50.0, "angpau", "Gift", "Cash"),
    ("+20 something", "income", 20.0, "something", "Other income", "Bank / QR"),
    ("atm 100", "withdrawal", 100.0, "ATM withdrawal", "ATM withdrawal", "Cash"),
    ("/atm 50", "withdrawal", 50.0, "ATM withdrawal", "ATM withdrawal", "Cash"),
    ("7.40 random thing", "spending", 7.4, "random thing", "Other", "Bank / QR"),
])
def test_parse(text, kind, amount, note, category, method):
    e = parse(text)
    assert (e.kind, e.amount, e.note, e.category, e.method) == (kind, amount, note, category, method)


@pytest.mark.parametrize("text", ["", "hello", "lunch", "0", "+0 nothing"])
def test_no_amount(text):
    assert parse(text) is None
