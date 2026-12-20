import os
import sqlite3
import json
import hashlib
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(HERE, "shop.db")
RETENTION_DB = os.path.join(HERE, "retention_test.db")
CERT_DIR = os.path.join(HERE, "erasure_certificates")


def get_active_db():
    if not os.path.isfile(DB_PATH):
        raise FileNotFoundError("Active database shop.db not found")
    return DB_PATH


def preview_user_data(user_id, action):
    if action not in ("delete", "anonymise"):
        raise ValueError("Action must be delete or anonymise")

    db_path = get_active_db()
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row

    user = con.execute(
        "SELECT id, name, email FROM users WHERE id=?", (user_id,)
    ).fetchone()

    if not user:
        con.close()
        raise ValueError("User not found in database")

    email = user["email"]
    counts = {
        "users": con.execute(
            "SELECT COUNT(*) FROM users WHERE id=?", (user_id,)
        ).fetchone()[0],
        "orders": con.execute(
            "SELECT COUNT(*) FROM orders WHERE user_id=?", (user_id,)
        ).fetchone()[0],
        "tickets": con.execute(
            "SELECT COUNT(*) FROM tickets WHERE user_id=?", (user_id,)
        ).fetchone()[0],
        "marketing_list": con.execute(
            "SELECT COUNT(*) FROM marketing_list WHERE email=?", (email,)
        ).fetchone()[0] if email else 0,
        "consent_records": con.execute(
            "SELECT COUNT(*) FROM consent_records WHERE user_id=?", (user_id,)
        ).fetchone()[0],
    }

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
        "database": os.path.basename(DB_PATH),
        "locations_processed": locations,
        "status": status,
        "note": (
            "Synthetic demonstration certificate. Database records were "
            "processed in shop.db; retained file backups and external "
            "systems are not automatically erased."
        )
    }

    filename = f"{user_id}_{action}_{certificate['certificate_id']}.json"
    path = os.path.join(CERT_DIR, filename)

    with open(path, "w", encoding="utf-8") as file:
        json.dump(certificate, file, indent=4)

    certificate["download_file"] = filename
    return certificate


def _sync_retention_db(user_id, email, action):
    """Keep retention_test.db consistent when a user is deleted or anonymised."""
    if not os.path.isfile(RETENTION_DB):
        return

    con = sqlite3.connect(RETENTION_DB)
    try:
        if action == "delete":
            if email:
                con.execute("DELETE FROM marketing_list WHERE email=?", (email,))
            con.execute("DELETE FROM tickets WHERE user_id=?", (user_id,))
            con.execute(
                "UPDATE orders SET ship_address=NULL, ship_phone=NULL WHERE user_id=?",
                (user_id,),
            )
            con.execute(
                "DELETE FROM retention_notices WHERE table_name='users' AND record_id=?",
                (user_id,),
            )
            con.execute("DELETE FROM users WHERE id=?", (user_id,))
        else:
            con.execute(
                """
                UPDATE users
                SET name=?, email=?, phone=NULL, dob=NULL,
                    city=NULL, pincode=NULL, address=NULL
                WHERE id=?
                """,
                (
                    f"Anonymous {user_id}",
                    f"anonymous_{user_id}@example.invalid",
                    user_id,
                ),
            )
            con.execute(
                "UPDATE orders SET ship_address=NULL, ship_phone=NULL WHERE user_id=?",
                (user_id,),
            )
            con.execute(
                """
                UPDATE tickets
                SET subject='Anonymised',
                    message='Personal information removed'
                WHERE user_id=?
                """,
                (user_id,),
            )
            if email:
                con.execute("DELETE FROM marketing_list WHERE email=?", (email,))
        con.commit()
    except sqlite3.Error:
        con.rollback()
    finally:
        con.close()


def erase_user_data(user_id, action):
    if action not in ("delete", "anonymise"):
        raise ValueError("Action must be delete or anonymise")

    db_path = get_active_db()
    con = sqlite3.connect(db_path)
    cur = con.cursor()

    try:
        cur.execute("SELECT * FROM users WHERE id=?", (user_id,))
        user = cur.fetchone()

        if not user:
            raise ValueError("User not found in database")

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

            cur.execute(
                "DELETE FROM consent_records WHERE user_id=?", (user_id,)
            )
            locations.append("consent_records")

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

    _sync_retention_db(user_id, email, action)

    cached_map = os.path.join(HERE, f"data_map_{user_id}.json")
    if os.path.isfile(cached_map):
        os.remove(cached_map)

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
