"""Render startup wrapper for DataGardian."""

import json
import os
import shutil
import sqlite3
import subprocess
import sys
from http.server import ThreadingHTTPServer

import app
import consent
import data_mapper
import erasure
import file_erasure
import retention

HERE = os.path.dirname(os.path.abspath(__file__))
SHOP_DB = os.path.join(HERE, "shop.db")
RETENTION_DB = retention.DB_PATH

REQUIRED_DIRS = (
    "logs",
    os.path.join("data", "analytics"),
    os.path.join("data", "exports"),
    os.path.join("data", "cache"),
    os.path.join("data", "backups"),
    "erasure_certificates",
    "data_test",
    "logs_test",
)


def ensure_directories():
    """Create all folders required by seed.py and demo modules."""
    for rel_path in REQUIRED_DIRS:
        os.makedirs(os.path.join(HERE, rel_path), exist_ok=True)


def ensure_seed_database():
    """Run seed.py when shop.db does not yet exist."""
    if os.path.exists(SHOP_DB):
        return
    print("Seeding synthetic database via seed.py...")
    subprocess.run(
        [sys.executable, os.path.join(HERE, "seed.py")],
        cwd=HERE,
        check=True,
    )


def ensure_consent_and_export_data():
    """Initialise consent and export monitoring tables with demo events if empty."""
    consent.initialize_consent()
    app.initialize_export_monitor()

    con = sqlite3.connect(SHOP_DB)
    try:
        audit_count = con.execute("SELECT COUNT(*) FROM consent_audit").fetchone()[0]
        export_count = con.execute(
            "SELECT COUNT(*) FROM export_security_events"
        ).fetchone()[0]
        ticket_count = con.execute("SELECT COUNT(*) FROM tickets").fetchone()[0]
    finally:
        con.close()

    if audit_count == 0:
        consent.record_consent("user_402", "marketing_sms", "granted")
        consent.record_consent("user_402", "marketing_sms", "withdrawn")
        consent.record_consent("user_402", "marketing_sms", "granted")

    consent.seed_missing_user_consents()

    if export_count == 0:
        app.record_export("staff_9", "tickets", ticket_count, "127.0.0.1")


def ensure_retention_data():
    """Prepare retention_test.db and initialise retention review notices."""
    if not os.path.exists(RETENTION_DB):
        shutil.copy2(SHOP_DB, RETENTION_DB)

    retention.initialize_retention()

    con = sqlite3.connect(RETENTION_DB)
    try:
        notice_count = con.execute(
            "SELECT COUNT(*) FROM retention_notices"
        ).fetchone()[0]
    finally:
        con.close()

    if notice_count == 0:
        retention.check_retention()


def ensure_data_mapping():
    """Generate the default data mapping JSON for user_402 if missing."""
    target_user = "user_402"
    output_path = os.path.join(HERE, f"data_map_{target_user}.json")
    if os.path.exists(output_path):
        return

    report = data_mapper.map_user_data(target_user)
    with open(output_path, "w", encoding="utf-8") as file:
        json.dump(report, file, indent=4)


def copy_dir_if_empty(src_name, dst_name):
    """Copy a synthetic data directory into its test directory if empty."""
    src = os.path.join(HERE, src_name)
    dst = os.path.join(HERE, dst_name)
    if not os.path.isdir(src):
        return
    if os.path.isdir(dst) and any(os.scandir(dst)):
        return
    shutil.copytree(src, dst, dirs_exist_ok=True)


def ensure_erasure_demo_state():
    """Prepare file-erasure test folders and isolated erasure demo databases."""
    copy_dir_if_empty("data", "data_test")
    copy_dir_if_empty("logs", "logs_test")

    erasure.get_demo_db("anonymise")
    erasure.get_demo_db("delete")

    if len(erasure.get_certificates()) == 0:
        erasure.erase_user_data("user_401", "anonymise")
        erasure.erase_user_data("user_403", "delete")
        file_erasure.erase_file_data("user_402", "anonymise")


def prepare_demo_environment():
    """Run all startup initialisation steps safely."""
    ensure_directories()
    ensure_seed_database()
    ensure_consent_and_export_data()
    ensure_retention_data()
    ensure_data_mapping()
    ensure_erasure_demo_state()


def main():
    prepare_demo_environment()

    port = int(os.environ.get("PORT", "8000"))
    print(f"DataGardian Privacy Engine running on http://0.0.0.0:{port}")
    server = ThreadingHTTPServer(("0.0.0.0", port), app.H)
    server.serve_forever()


if __name__ == "__main__":
    main()
