import sqlite3

c = sqlite3.connect("shop_test.db")

print("User:", c.execute(
    "SELECT id FROM users WHERE id=?", ("user_402",)
).fetchone())

print("Tables:", c.execute(
    "SELECT name FROM sqlite_master WHERE type='table'"
).fetchall())

c.close()