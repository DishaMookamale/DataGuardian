
import os
import sqlite3
import json
import hashlib
import shutil
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCE_DB = os.path.join(HERE, "shop.db")
CERT_DIR = os.path.join(HERE, "erasure_certificates")

DEMO_DATABASES = {
    "anonymise": os.path.join(HERE, "erasure_demo_anonymise.db"),
    "delete": os.path.join(HERE, "erasure_demo_delete.db")
}


def get_demo_db(action):
    if action not in DEMO_DATABASES:
        raise ValueError("Action must be delete or anonymise")

    target = DEMO_DATABASES[action]

    if not os.path.exists(target):
        if not os.path.isfile(SOURCE_DB):
            raise FileNotFoundError("Source demo database not found")
        shutil.copy2(SOURCE_DB, target)

    return target


def preview_user_data(user_id, action):
    db_path = get_demo_db(action)

    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row

    user = con.execute(
        "SELECT id, name FROM users WHERE id=?", (user_id,)
    ).fetchone()

    if not user:
        con.close()
        raise ValueError("User not found in this demo database")

    counts = {}
    for table in ("users", "orders", "tickets", "marketing_list"):
        if table == "users":
            sql = "SELECT COUNT(*) FROM users WHERE id=?"
        elif table == "marketing_list":
            email = con.execute(
                "SELECT email FROM users WHERE id=?", (user_id,)
            ).fetchone()["email"]
            sql = "SELECT COUNT(*) FROM marketing_list WHERE email=?"
            counts[table] = con.execute(sql, (email,)).fetchone()[0]
            continue
        else:
            sql = f"SELECT COUNT(*) FROM {table} WHERE user_id=?"

        counts[table] = con.execute(sql, (user_id,)).fetchone()[0]

    con.close()

    return {
        "user_id": user_id,
        "user_name": user["name"],
        "action": action,
        "database": os.path.basename(db_path),
        "record_counts": counts,
        "total_records": sum(counts.values())
    }


def generate_certificate(user_id, action, locations, status):
    os.makedirs(CERT_DIR, exist_ok=True)

    timestamp = datetime.now().isoformat(timespec="seconds")

    certificate = {
        "certificate_id": hashlib.sha256(
            f"{user_id}{action}{timestamp}".encode()
        ).hexdigest()[:16],
        "user_id": user_id,
        "action": action,
        "timestamp": timestamp,
        "database": os.path.basename(DEMO_DATABASES[action]),
        "locations_processed": locations,
        "status": status,
        "note": (
            "Synthetic demonstration certificate. This does not prove "
            "complete erasure from external systems or retained backups."
        )
    }

    filename = f"{user_id}_{action}_{certificate['certificate_id']}.json"
    path = os.path.join(CERT_DIR, filename)

    with open(path, "w", encoding="utf-8") as file:
        json.dump(certificate, file, indent=4)

    certificate["download_file"] = filename
    return certificate


def erase_user_data(user_id, action):
    if action not in ("delete", "anonymise"):
        raise ValueError("Action must be delete or anonymise")

    db_path = get_demo_db(action)
    con = sqlite3.connect(db_path)
    cur = con.cursor()

    try:
        cur.execute("SELECT * FROM users WHERE id=?", (user_id,))
        user = cur.fetchone()

        if not user:
            raise ValueError("User not found in this demo database")

        columns = [
            row[1] for row in cur.execute(
                "PRAGMA table_info(users)"
            ).fetchall()
        ]
        user_data = dict(zip(columns, user))
        email = user_data.get("email")

        locations = []

        if action == "delete":
            if email:
                cur.execute(
                    "DELETE FROM marketing_list WHERE email=?", (email,)
                )
            locations.append("marketing_list")

            cur.execute("DELETE FROM tickets WHERE user_id=?", (user_id,))
            locations.append("tickets")

            cur.execute("""
                UPDATE orders
                SET ship_address=NULL, ship_phone=NULL
                WHERE user_id=?
            """, (user_id,))
            locations.append("orders")

            cur.execute("DELETE FROM users WHERE id=?", (user_id,))
            locations.append("users")

        else:
            cur.execute("""
                UPDATE users
                SET name=?, email=?, phone=NULL, dob=NULL,
                    city=NULL, pincode=NULL, address=NULL
                WHERE id=?
            """, (
                f"Anonymous {user_id}",
                f"anonymous_{user_id}@example.invalid",
                user_id
            ))
            locations.append("users")

            cur.execute("""
                UPDATE orders
                SET ship_address=NULL, ship_phone=NULL
                WHERE user_id=?
            """, (user_id,))
            locations.append("orders")

            cur.execute("""
                UPDATE tickets
                SET subject='Anonymised',
                    message='Personal information removed'
                WHERE user_id=?
            """, (user_id,))
            locations.append("tickets")

            if email:
                cur.execute(
                    "DELETE FROM marketing_list WHERE email=?", (email,)
                )
            locations.append("marketing_list")

        con.commit()

    except Exception:
        con.rollback()
        raise

    finally:
        con.close()

    return generate_certificate(user_id, action, locations, "completed")


def get_certificates():
    os.makedirs(CERT_DIR, exist_ok=True)
    results = []

    for filename in sorted(os.listdir(CERT_DIR), reverse=True):
        if not filename.endswith(".json"):
            continue

        path = os.path.join(CERT_DIR, filename)
        try:
            with open(path, "r", encoding="utf-8") as file:
                data = json.load(file)
                data["download_file"] = filename
                results.append(data)
        except (OSError, json.JSONDecodeError):
            continue

    return results
