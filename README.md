# Budget bot

Track your money by sending receipts to your own Telegram bot, or type it in the chat!

- 📸 **Share a Maybank QR receipt** (or any bank / e-wallet screenshot) to the bot and it logs the amount, shop, date and category.
- 🧾 **Snap a paper receipt** and it finds the TOTAL. If it can't, it asks you for the number.
- ⌨️ **Or type it**: `12.50 nasi lemak`, `12 cash grab`, `+500 allowance`, `atm 100`.
- 💵 **Cash is tracked too**: cash spending, cash income and ATM withdrawals give you a "cash in hand" number.
- 📊 **Dashboard** on your home network: monthly money in / spent / left, where it went, add, edit or delete entries, CSV export.

Everything runs on your own machine and is free: receipts are read with [Tesseract OCR](https://github.com/tesseract-ocr/tesseract) locally, and data is kept in a SQLite file in `./data`.

## Using the bot

| You send | What happens |
|---|---|
| A receipt screenshot, photo or PDF | Logged as spending (or income for "Received from" slips). Buttons let you fix the amount, name, category, how you paid, or delete it. |
| `12.50 nasi lemak` or `nasi lemak 12.50` | Spending, category guessed from the words |
| `12 cash teh tarik` | Cash spending |
| `+500 allowance` | Money in |
| `+50 cash duit raya` | Cash money in |
| `atm 100` | Took RM100 out as cash (not counted as spending) |
| `/month` | This month's totals and categories |
| `/today` | What you logged today |
| `/undo` | Delete the last entry |
| `/cashnow 37` | "I actually have RM37 cash": fixes the cash count |

The same receipt sent twice is only logged once (it checks the bank reference number).

## Setup on a Proxmox VM

What it needs: a small Debian or Ubuntu VM (1 vCPU, 1 GB RAM, 8 GB disk is plenty) with internet access. It doesn't need a public IP or port forwarding: the bot connects out to Telegram.

### 1. Make your Telegram bot (2 minutes)

1. In Telegram, open **@BotFather** and send `/newbot`.
2. Pick a name and a username ending in `bot`.
3. Copy the token it gives you (looks like `123456789:AAH...`). Keep it private.

### 2. Install Docker on the VM

```bash
sudo apt update && sudo apt install -y git curl
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER   # then log out and back in
```

### 3. Get the code and add your token

```bash
git clone https://github.com/hafeezf1tri/budgetrepo.git budget-bot
cd budget-bot
cp .env.example .env
nano .env        # paste TELEGRAM_TOKEN, and set WEB_URL to http://<vm-ip>:8080
```

### 4. Start it

```bash
docker compose up -d --build
docker compose logs -f bot     # Ctrl+C to stop watching
```

### 5. Claim your bot

Open your bot in Telegram and send `/start`. The first person to message it becomes its owner and everyone else is ignored. Then send it a receipt.

The dashboard is at `http://<vm-ip>:8080` from any device on your home network.

### Updating later

```bash
cd budget-bot && git pull && docker compose up -d --build
```

### Backups

All your data is one file: `data/budget.db`. Copy it somewhere (or include the VM in your Proxmox backups). The dashboard also has **Export CSV**.

## Running it on your computer instead (for development)

Needs Python 3.10+ and Tesseract (`sudo apt install tesseract-ocr`, `brew install tesseract`, or the Windows installer from the Tesseract docs).

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env   # add your token
set -a; source .env; set +a
python -m budgetbot.bot                 # the bot
flask --app budgetbot.web run -p 8080   # the dashboard, in another terminal
pytest                                  # tests
```

## How receipt reading works

`budgetbot/ocr.py` runs Tesseract on the image (normal, then high-contrast if needed). For PDFs it uses the text inside the PDF directly, and OCRs the page if it is a scan. Then it picks out:

- **Amount**: on bank screenshots, the `RM` amount; on paper receipts, the `TOTAL` / `GRAND TOTAL` / `JUMLAH` line, skipping subtotal, cash tendered and change.
- **Shop**: the "Merchant name" / "Recipient" line on bank screenshots, or the first line of a paper receipt.
- **Date, time, reference number**, and **how you paid** (bank/QR, e-wallet, card, cash).

Bank screenshots read reliably. Paper receipts are best effort (crumpled or faded ones can miss), which is why every entry has a 💰 Amount fix button. If your bank labels things differently (say, "Pay to" vs "Recipient"), add the label to `LABELS_AFTER` in `ocr.py`.

Categories and their keywords live in `budgetbot/categories.py`, so you can add your usual shops there.
