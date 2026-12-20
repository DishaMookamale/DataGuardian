
import os
import re
import json
import sqlite3
import shutil
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(HERE, "shop.db")

TEST_DIRECTORIES = [
    os.path.join(HERE, "data_test"),
    os.path.join(HERE, "logs_test")
]

BACKUP_DIR = os.path.join(HERE, "file_erasure_backups")
CERT_DIR = os.path.join(HERE, "erasure_certificates")


def get_user_identifiers(user_id):
    """Get personal identifiers from the original database."""
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row

    user = con.execute(
        "SELECT * FROM users WHERE id = ?", (user_id,)
    ).fetchone()

    con.close()

    if not user:
        raise ValueError("User not found in original database.")

    user = dict(user)

    identifiers = [
        user_id,
        user.get("name"),
        user.get("email"),
        user.get("phone")
    ]

    return [str(value) for value in identifiers if value]


def redact_text(text, identifiers):
    """Replace matching personal identifiers in text."""
    if not isinstance(text, str):
        return text, 0

    total = 0

    # Replace longer identifiers first.
    for identifier in sorted(identifiers, key=len, reverse=True):
        if identifier.isdigit() and len(identifier) >= 10:
            # Match phone numbers even when formatted differently.
            pattern = r"\D*".join(re.escape(char) for char in identifier)
        else:
            pattern = re.escape(identifier)

        text, count = re.subn(
            pattern,
            "[REDACTED]",
            text,
            flags=re.IGNORECASE
        )
        total += count

    return text, total


def redact_json(data, identifiers):
    """Recursively redact JSON keys and values."""
    total = 0

    if isinstance(data, dict):
        updated = {}

        for key, value in data.items():
            new_key, count = redact_text(str(key), identifiers)
            total += count

            new_value, count = redact_json(value, identifiers)
            total += count

            updated[new_key] = new_value

        return updated, total

    if isinstance(data, list):
        updated = []

        for item in data:
            new_item, count = redact_json(item, identifiers)
            total += count
            updated.append(new_item)

        return updated, total

    if isinstance(data, str):
        return redact_text(data, identifiers)

    if isinstance(data, (int, float)):
        new_value, count = redact_text(str(data), identifiers)

        if count:
            return new_value, count

    return data, total


def create_backup(path, relative_path, timestamp):
    """Save a copy before modifying the file."""
    backup_path = os.path.join(
        BACKUP_DIR,
        timestamp,
        relative_path
    )

    os.makedirs(os.path.dirname(backup_path), exist_ok=True)
    shutil.copy2(path, backup_path)

    return backup_path


def process_file(path, identifiers, timestamp):
    """Back up and redact one JSON or log file."""
    relative_path = os.path.relpath(path, HERE)

    backup_path = create_backup(
        path, relative_path, timestamp
    )

    replacements = 0

    if path.lower().endswith(".json"):
        with open(path, "r", encoding="utf-8") as file:
            content = json.load(file)

        updated, replacements = redact_json(
            content, identifiers
        )

        with open(path, "w", encoding="utf-8") as file:
            json.dump(updated, file, indent=4)

    elif path.lower().endswith(".log"):
        with open(path, "r", encoding="utf-8", errors="ignore") as file:
            content = file.read()

        updated, replacements = redact_text(
            content, identifiers
        )

        with open(path, "w", encoding="utf-8") as file:
            file.write(updated)

    return {
        "file": relative_path,
        "backup": backup_path,
        "replacements": replacements,
        "status": "processed"
    }


def erase_file_data(user_id, action):
    """Redact user identifiers from copied JSON and log files."""
    if action not in ("delete", "anonymise"):
        raise ValueError("Action must be delete or anonymise.")

    identifiers = get_user_identifiers(user_id)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    results = []
    errors = []

    for directory in TEST_DIRECTORIES:
        if not os.path.isdir(directory):
            errors.append(f"Missing test folder: {directory}")
            continue

        for root, folders, files in os.walk(directory):
            for filename in files:
                path = os.path.join(root, filename)

                if not filename.lower().endswith((".json", ".log")):
                    continue

                try:
                    result = process_file(
                        path, identifiers, timestamp
                    )
                    results.append(result)

                except Exception as error:
                    errors.append(
                        f"{os.path.relpath(path, HERE)}: {error}"
                    )

    certificate = {
        "user_id": user_id,
        "action": action,
        "timestamp": timestamp,
        "file_results": results,
        "files_processed": len(results),
        "total_replacements": sum(
            item["replacements"] for item in results
        ),
        "errors": errors,
        "status": "completed" if not errors else "partial",
        "note": (
            "File identifiers were redacted. Original file backups "
            "were preserved. This operation does not remove entire "
            "JSON records or prove complete erasure."
        )
    }

    os.makedirs(CERT_DIR, exist_ok=True)

    certificate_path = os.path.join(
        CERT_DIR,
        f"{user_id}_file_{action}_{timestamp}.json"
    )

    with open(certificate_path, "w", encoding="utf-8") as file:
        json.dump(certificate, file, indent=4)

    certificate["certificate_path"] = certificate_path

    return certificate


if __name__ == "__main__":
    print("File Erasure Engine")
    print("Test folders: data_test and logs_test")
    print("Original folders are not modified.")
    print("Ready for testing.")

