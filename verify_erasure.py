import sqlite3

databases = [
    "shop.db",
    "erasure_demo_anonymise.db",
    "erasure_demo_delete.db"
]

for db in databases:
    con = sqlite3.connect(db)
    cur = con.cursor()

    user = cur.execute(
        "SELECT name FROM users WHERE id=?",
        ("user_402",)
    ).fetchone()

    print("\nDatabase:", db)
    print("User exists:", user is not None)
    print("User name:", user[0] if user else "Not found")

    con.close()