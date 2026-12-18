SPENDING = [
    "Food & Drinks",
    "Groceries",
    "Transport",
    "Shopping",
    "Bills",
    "Entertainment",
    "Health",
    "Education",
    "Transfers",
    "Other",
]
INCOME = ["Allowance", "Part-time / Salary", "Gift", "Refund", "Other income"]

EMOJI = {
    "Food & Drinks": "🍜", "Groceries": "🛒", "Transport": "🚗", "Shopping": "🛍",
    "Bills": "🧾", "Entertainment": "🎮", "Health": "💊", "Education": "📚",
    "Transfers": "🔁", "Other": "📦", "Allowance": "💰", "Part-time / Salary": "💼",
    "Gift": "🎁", "Refund": "↩️", "Other income": "💵",
}

# Lowercase keyword -> category, used for typed entries like "12.50 nasi lemak".
KEYWORDS = {
    "Food & Drinks": [
        "nasi", "mee", "mamak", "roti", "kopi", "coffee", "tea", "teh", "boba", "lunch",
        "dinner", "breakfast", "makan", "food", "kfc", "mcd", "mcdonald", "starbucks",
        "zus", "tealive", "chagee", "foodpanda", "grabfood", "shopeefood", "cafe", "snack",
        "drink", "pizza", "burger", "sushi", "ayam", "char kuey", "laksa",
    ],
    "Groceries": [
        "grocer", "mydin", "lotus", "aeon", "jaya grocer", "99 speedmart", "speedmart",
        "7-eleven", "7eleven", "family mart", "familymart", "kk mart", "village grocer",
        "econsave", "giant", "pasar",
    ],
    "Transport": [
        "grab", "petrol", "minyak", "fuel", "shell", "petronas", "caltex", "bhp", "parking",
        "toll", "lrt", "mrt", "ktm", "bus", "rapid", "touch n go", "tng reload", "e-hailing",
        "airasia ride", "indrive", "train", "flight",
    ],
    "Shopping": [
        "shopee", "lazada", "tiktok shop", "uniqlo", "clothes", "shirt", "shoes", "mr diy",
        "mrdiy", "daiso", "watsons", "guardian", "ikea",
    ],
    "Bills": [
        "bill", "phone", "prepaid", "postpaid", "reload", "unifi", "maxis", "celcom", "digi",
        "u mobile", "yes ", "tnb", "electric", "water", "rent", "sewa", "wifi", "internet",
        "subscription", "netflix", "spotify", "youtube premium", "icloud",
    ],
    "Entertainment": ["movie", "cinema", "gsc", "tgv", "game", "steam", "concert", "karaoke", "bowling"],
    "Health": ["clinic", "klinik", "pharmacy", "farmasi", "doctor", "medicine", "ubat", "dentist", "gym"],
    "Education": ["book", "buku", "course", "tuition", "yuran", "fees", "stationery", "print", "udemy"],
    "Transfers": ["transfer", "duitnow to", "pinjam", "hutang", "send to", "bayar balik"],
    "Allowance": ["allowance", "elaun", "pocket money", "duit belanja", "ptptn", "scholarship", "biasiswa"],
    "Part-time / Salary": ["salary", "gaji", "part time", "part-time", "parttime", "freelance", "commission", "wage"],
    "Gift": ["gift", "hadiah", "duit raya", "angpau", "ang pau", "birthday"],
    "Refund": ["refund", "cashback", "rebate"],
}


def guess(kind: str, text: str) -> str:
    text = (text or "").lower()
    allowed = SPENDING if kind == "spending" else INCOME
    for category, words in KEYWORDS.items():
        if category in allowed and any(w in text for w in words):
            return category
    return "Other" if kind == "spending" else "Other income"


def label(category: str) -> str:
    return f"{EMOJI.get(category, '')} {category}".strip()
