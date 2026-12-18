import pytest

from budgetbot import config, db


@pytest.fixture(autouse=True)
def tmp_data(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(config, "WEB_PASSWORD", "")


def test_summary_and_cash():
    db.add(kind="income", amount=500, category="Allowance", via="text", date="2026-12-01")
    db.add(kind="spending", amount=12.5, category="Food & Drinks", via="text", date="2026-12-02")
    db.add(kind="spending", amount=10, category="Transport", method="Cash", via="text", date="2026-12-03")
    db.add(kind="withdrawal", amount=50, category="ATM withdrawal", method="Cash", via="text", date="2026-12-03")
    db.add(kind="spending", amount=99, category="Shopping", via="text", date="2026-11-30")
    s = db.summarize(db.in_month("2026-12"))
    assert (s["income"], s["spending"], s["left"], s["cash_spending"]) == (500, 22.5, 477.5, 10)
    assert list(s["by_category"]) == ["Food & Drinks", "Transport"]
    assert db.cash_in_hand() == 40


def test_duplicate_reference_blocked():
    db.add(kind="spending", amount=1, category="Other", via="receipt", reference="REF123")
    assert db.find_reference("REF123")["amount"] == 1
    with pytest.raises(Exception):
        db.add(kind="spending", amount=1, category="Other", via="receipt", reference="REF123")
    db.add(kind="spending", amount=1, category="Other", via="text")  # empty references don't clash
    db.add(kind="spending", amount=1, category="Other", via="text")


def test_web_pages():
    from budgetbot.web import app
    c = app.test_client()
    r = c.post("/add", data={"kind": "spending", "amount": "12.50", "note": "nasi lemak", "category": "",
                             "method": "Cash", "date": "2026-12-18"})
    assert r.status_code == 302
    html = c.get("/?month=2026-12").get_data(as_text=True)
    assert "nasi lemak" in html and "RM12.50" in html and "Food &amp; Drinks" in html
    assert "nasi lemak" in c.get("/export.csv").get_data(as_text=True)
    tx = db.last()
    c.post(f"/delete/{tx['id']}")
    assert db.last() is None
    assert c.get("/?month=bad").status_code == 400


def test_web_edit():
    from budgetbot.web import app
    c = app.test_client()
    tx_id = db.add(kind="spending", amount=5, category="Other", merchant="MBB QR 123", via="receipt",
                   date="2026-12-10")
    r = c.post(f"/edit/{tx_id}", data={"name": "Kedai Runcit Ali", "note": "groceries", "amount": "6.20",
                                      "category": "Food & Drinks", "method": "Cash", "date": "2026-11-30"})
    assert r.status_code == 302 and "month=2026-11" in r.headers["Location"]
    tx = db.get(tx_id)
    assert (tx["merchant"], tx["note"], tx["amount"], tx["category"], tx["method"], tx["date"]) == \
        ("Kedai Runcit Ali", "groceries", 6.2, "Food & Drinks", "Cash", "2026-11-30")
    assert "Kedai Runcit Ali" in c.get("/?month=2026-11").get_data(as_text=True)
    c.post(f"/edit/{tx_id}", data={"name": "x", "amount": "1", "category": "Nope", "date": "2026-11-30"})
    assert db.get(tx_id)["category"] == "Food & Drinks"  # bad category ignored
    assert c.post(f"/edit/{tx_id}", data={"amount": "-1", "date": "2026-11-30"}).status_code == 400
    assert c.post("/edit/9999", data={"amount": "1", "date": "2026-11-30"}).status_code == 404


def test_web_password(monkeypatch):
    from budgetbot.web import app
    monkeypatch.setattr(config, "WEB_PASSWORD", "secret")
    c = app.test_client()
    assert c.get("/").status_code == 401
    assert c.get("/", auth=("me", "secret")).status_code == 200
