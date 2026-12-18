"""Small dashboard for your home network: totals, categories, add/delete entries, CSV export."""
import csv
import io
import re
from datetime import datetime

from flask import Flask, Response, abort, redirect, render_template, request, url_for

from . import categories, config, db

app = Flask(__name__)
METHODS = ["Bank / QR", "Cash", "Card", "E-wallet"]


@app.before_request
def password():
    if not config.WEB_PASSWORD:
        return None
    auth = request.authorization
    if auth and auth.password == config.WEB_PASSWORD:
        return None
    return Response("Password needed", 401, {"WWW-Authenticate": 'Basic realm="Budget"'})


def shift(month: str, delta: int) -> str:
    y, m = map(int, month.split("-"))
    m += delta
    y, m = y + (m - 1) // 12, (m - 1) % 12 + 1
    return f"{y:04d}-{m:02d}"


@app.get("/")
def index():
    month = request.args.get("month") or config.now().strftime("%Y-%m")
    if not re.fullmatch(r"\d{4}-\d{2}", month):
        abort(400)
    rows = db.in_month(month)
    summary = db.summarize(rows)
    top = max(summary["by_category"].values(), default=0)
    return render_template(
        "index.html", month=month, month_name=datetime.strptime(month, "%Y-%m").strftime("%B %Y"),
        prev=shift(month, -1), next=shift(month, 1), rows=rows, s=summary, top=top,
        cash=db.cash_in_hand(), money=config.money, label=categories.label,
        spending_cats=categories.SPENDING, income_cats=categories.INCOME, methods=METHODS,
        today=config.now().strftime("%Y-%m-%d"))


@app.post("/add")
def add():
    f = request.form
    kind = f.get("kind")
    try:
        amount = round(float(f.get("amount", "").replace(",", "")), 2)
        datetime.strptime(f.get("date", ""), "%Y-%m-%d")
    except ValueError:
        abort(400)
    if kind not in ("spending", "income", "withdrawal") or amount <= 0:
        abort(400)
    cats = {"spending": categories.SPENDING, "income": categories.INCOME}.get(kind, ["ATM withdrawal"])
    category = f.get("category") if f.get("category") in cats else cats[0] if kind == "withdrawal" else \
        categories.guess(kind, f.get("note", ""))
    method = "Cash" if kind == "withdrawal" else (f.get("method") if f.get("method") in METHODS else "Bank / QR")
    db.add(kind=kind, amount=amount, category=category, note=f.get("note", "").strip()[:200], method=method,
           date=f["date"], time="", via="web")
    return redirect(url_for("index", month=f["date"][:7]))


@app.post("/edit/<int:tx_id>")
def edit(tx_id):
    tx = db.get(tx_id)
    if tx is None:
        abort(404)
    f = request.form
    try:
        amount = round(float(f.get("amount", "").replace(",", "")), 2)
        datetime.strptime(f.get("date", ""), "%Y-%m-%d")
    except ValueError:
        abort(400)
    if amount <= 0:
        abort(400)
    changes = dict(amount=amount, date=f["date"], merchant=f.get("name", "").strip()[:200],
                   note=f.get("note", "").strip()[:200])
    if tx["kind"] != "withdrawal":
        cats = categories.SPENDING if tx["kind"] == "spending" else categories.INCOME
        if f.get("category") in cats:
            changes["category"] = f["category"]
        if f.get("method") in METHODS:
            changes["method"] = f["method"]
    db.update(tx_id, **changes)
    return redirect(url_for("index", month=f["date"][:7]))


@app.post("/delete/<int:tx_id>")
def delete(tx_id):
    tx = db.get(tx_id)
    db.delete(tx_id)
    return redirect(url_for("index", month=tx["date"][:7] if tx else None))


@app.get("/export.csv")
def export():
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["date", "time", "type", "amount", "category", "merchant", "note", "paid_with", "via", "reference"])
    for r in db.all_rows():
        w.writerow([r["date"], r["time"], r["kind"], f"{r['amount']:.2f}", r["category"], r["merchant"], r["note"],
                    r["method"], r["via"], r["reference"] or ""])
    return Response(out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=budget.csv"})
