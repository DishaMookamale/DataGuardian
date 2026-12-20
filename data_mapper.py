
import os
import json
import sqlite3
import re

HERE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(HERE, "shop.db")

DATA_DIRS = [
    os.path.join(HERE, "data"),
    os.path.join(HERE, "logs")
]


def get_user_details(user_id):
    """Fetch the user's identifying details from the database."""
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row

    row = con.execute(
        "SELECT * FROM users WHERE id = ?", (user_id,)
    ).fetchone()

    con.close()

    if not row:
        raise ValueError(f"User {user_id} was not found.")

    return dict(row)


def make_identifiers(user):
    """Create identifiers used to locate the user's data."""
    identifiers = {
        "user_id": str(user.get("id", "")).lower(),
        "name": str(user.get("name", "")).lower(),
        "email": str(user.get("email", "")).lower(),
        "phone": str(user.get("phone", "")).lower()
    }

    phone = re.sub(r"\D", "", identifiers["phone"])

    if phone:
        identifiers["phone_digits"] = phone
        identifiers["phone_last10"] = phone[-10:]

    return {
        key: value
        for key, value in identifiers.items()
        if value
    }


def matching_identifiers(value, identifiers):
    """Check which user identifiers appear in a value."""
    text = str(value).lower()
    digits = re.sub(r"\D", "", text)

    matches = []

    for key, identifier in identifiers.items():
        if key.startswith("phone"):
            if identifier and identifier in digits:
                matches.append(key)
        elif identifier and identifier in text:
            matches.append(key)

    return matches


def scan_database(user_id, identifiers):
    """Find matching records in all database tables."""
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row

    results = []

    tables = [
        "users",
        "orders",
        "tickets",
        "marketing_list"
    ]

    for table in tables:
        rows = con.execute(f"SELECT * FROM {table}").fetchall()
        matched_rows = []

        for row in rows:
            record = dict(row)
            matched_fields = []

            for field, value in record.items():
                if matching_identifiers(value, identifiers):
                    matched_fields.append(field)

            if matched_fields:
                matched_rows.append({
                    "matched_fields": matched_fields
                })

        if matched_rows:
            results.append({
                "storage": "SQLite database",
                "table": table,
                "record_count": len(matched_rows),
                "records": matched_rows
            })

    con.close()
    return results


def scan_json_file(path, identifiers):
    """Find matching values inside a JSON file."""
    matches = []

    def inspect(value, current_path="$"):
        if isinstance(value, dict):
            for key, item in value.items():
                inspect(item, f"{current_path}.{key}")

        elif isinstance(value, list):
            for index, item in enumerate(value):
                inspect(item, f"{current_path}[{index}]")

        else:
            found = matching_identifiers(value, identifiers)

            if found:
                matches.append({
                    "location": current_path,
                    "matched_identifiers": found
                })

    try:
        with open(path, "r", encoding="utf-8") as file:
            content = json.load(file)

        inspect(content)

    except (json.JSONDecodeError, UnicodeDecodeError, OSError):
        return []

    return matches


def scan_log_file(path, identifiers):
    """Find matching lines inside application log files."""
    matches = []

    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as file:
            for line_number, line in enumerate(file, start=1):
                found = matching_identifiers(line, identifiers)

                if found:
                    matches.append({
                        "line_number": line_number,
                        "matched_identifiers": found
                    })

    except OSError:
        return []

    return matches


def scan_files(identifiers):
    """Scan JSON and log files inside data and logs folders."""
    results = []

    for directory in DATA_DIRS:
        if not os.path.exists(directory):
            continue

        for root, folders, files in os.walk(directory):
            for filename in files:
                path = os.path.join(root, filename)
                relative_path = os.path.relpath(path, HERE)

                if filename.lower().endswith(".json"):
                    matches = scan_json_file(path, identifiers)

                elif filename.lower().endswith(".log"):
                    matches = scan_log_file(path, identifiers)

                else:
                    continue

                if matches:
                    results.append({
                        "storage": "File storage",
                        "file": relative_path,
                        "match_count": len(matches),
                        "matches": matches
                    })

    return results


def map_user_data(user_id):
    """Create a data-location report for one user."""
    user = get_user_details(user_id)
    identifiers = make_identifiers(user)

    database_results = scan_database(user_id, identifiers)
    file_results = scan_files(identifiers)

    report = {
        "user_id": user_id,
        "user_name": user.get("name"),
        "database_locations": database_results,
        "file_locations": file_results,
        "total_database_tables": len(database_results),
        "total_files_found": len(file_results)
    }

    return report


if __name__ == "__main__":
    target_user = "user_402"

    try:
        report = map_user_data(target_user)

        output_path = os.path.join(
            HERE, f"data_map_{target_user}.json"
        )

        with open(output_path, "w", encoding="utf-8") as file:
            json.dump(report, file, indent=4)

        print("Privacy Digital Twin - Data Mapping")
        print("------------------------------------")
        print("User ID:", target_user)
        print("Database tables found:", report["total_database_tables"])
        print("Files found:", report["total_files_found"])
        print("Report saved to:", output_path)

        for item in report["database_locations"]:
            print(
                "Database:",
                item["table"],
                "- Records:",
                item["record_count"]
            )

        for item in report["file_locations"]:
            print(
                "File:",
                item["file"],
                "- Matches:",
                item["match_count"]
            )

    except Exception as error:
        print("Data mapping failed:", error)
