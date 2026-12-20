
import sqlite3
import os
import hashlib
import json
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, "shop.db")


def connect():
    return sqlite3.connect(DB)


def initialize_consent():
    con = connect()

    con.execute("""
        CREATE TABLE IF NOT EXISTS consent_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL,
            purpose TEXT NOT NULL,
            status TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE(user_id, purpose)
        )
    """)

    con.execute("""
        CREATE TABLE IF NOT EXISTS consent_audit (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL,
            purpose TEXT NOT NULL,
            action TEXT NOT NULL,
            timestamp TEXT NOT NULL,
            previous_hash TEXT,
            event_hash TEXT NOT NULL
        )
    """)

    con.commit()
    con.close()


def record_consent(user_id, purpose, status):

    if status not in ("granted", "withdrawn"):
        raise ValueError("Invalid consent status")

    con = connect()
    cur = con.cursor()

    timestamp = datetime.now().isoformat()

    cur.execute("""
        SELECT event_hash FROM consent_audit
        ORDER BY id DESC LIMIT 1
    """)

    result = cur.fetchone()
    previous_hash = result[0] if result else "GENESIS"

    event = {
        "user_id": user_id,
        "purpose": purpose,
        "action": status,
        "timestamp": timestamp,
        "previous_hash": previous_hash
    }

    event_hash = hashlib.sha256(
        json.dumps(event, sort_keys=True).encode()
    ).hexdigest()

    cur.execute("""
        INSERT INTO consent_records
        (user_id, purpose, status, updated_at)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(user_id, purpose)
        DO UPDATE SET
            status=excluded.status,
            updated_at=excluded.updated_at
    """, (user_id, purpose, status, timestamp))

    cur.execute("""
        INSERT INTO consent_audit
        (user_id, purpose, action, timestamp,
         previous_hash, event_hash)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (
        user_id,
        purpose,
        status,
        timestamp,
        previous_hash,
        event_hash
    ))

    con.commit()
    con.close()

    return event_hash


def check_consent(user_id, purpose):

    con = connect()

    result = con.execute("""
        SELECT status FROM consent_records
        WHERE user_id=? AND purpose=?
    """, (user_id, purpose)).fetchone()

    con.close()

    return result is not None and result[0] == "granted"


def get_consents(user_id):

    con = connect()

    result = con.execute("""
        SELECT purpose, status, updated_at
        FROM consent_records
        WHERE user_id=?
    """, (user_id,)).fetchall()

    con.close()

    return [
        {
            "purpose": r[0],
            "status": r[1],
            "updated_at": r[2]
        }
        for r in result
    ]


def verify_consent_audit():

    con = connect()

    records = con.execute("""
        SELECT id, user_id, purpose, action,
               timestamp, previous_hash, event_hash
        FROM consent_audit
        ORDER BY id ASC
    """).fetchall()

    previous_hash = "GENESIS"

    for record in records:

        record_id = record[0]
        user_id = record[1]
        purpose = record[2]
        action = record[3]
        timestamp = record[4]
        stored_previous = record[5]
        stored_hash = record[6]

        # Verify previous hash connection
        if stored_previous != previous_hash:

            con.close()

            return {
                "valid": False,
                "message": "Previous hash mismatch",
                "record_id": record_id
            }

        # Recreate original event
        event = {
            "user_id": user_id,
            "purpose": purpose,
            "action": action,
            "timestamp": timestamp,
            "previous_hash": previous_hash
        }

        # Calculate SHA256 hash again
        calculated_hash = hashlib.sha256(
            json.dumps(event, sort_keys=True).encode()
        ).hexdigest()

        # Compare calculated and stored hashes
        if calculated_hash != stored_hash:

            con.close()

            return {
                "valid": False,
                "message": "Record tampering detected",
                "record_id": record_id
            }

        previous_hash = stored_hash

    con.close()

    return {
        "valid": True,
        "message": "Consent audit chain verified successfully",
        "total_records": len(records)
    }
