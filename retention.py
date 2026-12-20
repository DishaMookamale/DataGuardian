
import sqlite3
import os
import json
from datetime import datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))

# Only the copied test database is used.
DB_PATH = os.path.join(HERE, "retention_test.db")

# Demo retention periods (days).
# These are configurable project examples, not legal requirements.
RETENTION_POLICIES = {
    "users": 365,
    "orders": 730,
    "tickets": 365
}


def initialize_retention():
    conn = sqlite3.connect(DB_PATH)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS retention_notices (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            table_name TEXT NOT NULL,
            record_id TEXT NOT NULL,
            created_at TEXT,
            expiry_date TEXT,
            status TEXT NOT NULL,
            notice_created_at TEXT NOT NULL,
            UNIQUE(table_name, record_id)
        )
    """)

    conn.commit()
    conn.close()


def check_retention(as_of=None):
    if as_of is None:
        today = datetime.now()
    else:
        today = datetime.strptime(as_of, "%Y-%m-%d")

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    results = []

    for table, retention_days in RETENTION_POLICIES.items():

        if table == "users":
            id_column = "id"
        else:
            id_column = "id"

        rows = conn.execute(
            f"SELECT {id_column}, created_at FROM {table}"
        ).fetchall()

        for row in rows:
            record_id = str(row[id_column])
            created_value = row["created_at"]

            if not created_value:
                continue

            try:
                created_date = datetime.fromisoformat(created_value)
            except ValueError:
                continue

            expiry_date = created_date + timedelta(days=retention_days)

            if today >= expiry_date:
                status = "eligible_for_review"
            else:
                status = "within_retention"

            results.append({
                "table": table,
                "record_id": record_id,
                "created_at": created_value,
                "expiry_date": expiry_date.isoformat(),
                "status": status
            })

            if status == "eligible_for_review":
                conn.execute("""
                    INSERT OR IGNORE INTO retention_notices
                    (table_name, record_id, created_at,
                     expiry_date, status, notice_created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (
                    table,
                    record_id,
                    created_value,
                    expiry_date.isoformat(),
                    status,
                    today.isoformat()
                ))

    conn.commit()
    conn.close()

    return results


def show_retention_report(as_of=None):
    results = check_retention(as_of)

    print("\n===== RETENTION MANAGEMENT REPORT =====")

    for table in RETENTION_POLICIES:
        table_records = [
            item for item in results if item["table"] == table
        ]

        expired = sum(
            1 for item in table_records
            if item["status"] == "eligible_for_review"
        )

        print(f"\nTable: {table}")
        print(f"Retention period: {RETENTION_POLICIES[table]} days")
        print(f"Total records checked: {len(table_records)}")
        print(f"Eligible for review: {expired}")
        print(f"Within retention: {len(table_records) - expired}")

    print("\nExpired records are marked for review.")
    print("No database records have been deleted.")

    return results


if __name__ == "__main__":
    initialize_retention()
    show_retention_report()
