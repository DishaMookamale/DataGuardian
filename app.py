
"""DataGardian - Privacy-aware Shopping Application"""

import hmac
import sqlite3
import json
import os
import time
import re
from urllib.parse import urlparse, parse_qs
from http.server import BaseHTTPRequestHandler, HTTPServer, ThreadingHTTPServer

from consent import (
    initialize_consent,
    check_consent,
    get_consents,
    verify_consent_audit
)

from erasure import (
    preview_user_data,
    erase_user_data,
    get_certificates
)

from data_mapper import map_user_data

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, "shop.db")
FRONTEND = os.path.join(HERE, "frontend")
RETENTION_DB = os.path.join(HERE, "retention_test.db")
CERT_DIR = os.path.join(HERE, "erasure_certificates")
BULK_EXPORT_THRESHOLD = 100


def q(sql, a=()):
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    try:
        return [dict(x) for x in c.execute(sql, a)]
    finally:
        c.close()


def log(f, line):
    os.makedirs(os.path.join(HERE, "logs"), exist_ok=True)
    with open(os.path.join(HERE, "logs", f), "a") as file:
        file.write(time.strftime("%Y-%m-%d %H:%M:%S ") + line + "\n")


def initialize_export_monitor():
    c = sqlite3.connect(DB)
    c.execute("""
        CREATE TABLE IF NOT EXISTS export_security_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            admin_id TEXT NOT NULL,
            table_name TEXT NOT NULL,
            records_exported INTEGER NOT NULL,
            ip_address TEXT,
            status TEXT NOT NULL,
            event_time TEXT NOT NULL
        )
    """)
    c.commit()
    c.close()


def record_export(admin_id, table_name, count, ip_address):
    status = "SUSPICIOUS" if count > BULK_EXPORT_THRESHOLD else "NORMAL"
    event_time = time.strftime("%Y-%m-%d %H:%M:%S")

    c = sqlite3.connect(DB)
    c.execute("""
        INSERT INTO export_security_events
        (admin_id, table_name, records_exported, ip_address, status, event_time)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (admin_id, table_name, count, ip_address, status, event_time))
    c.commit()
    c.close()

    log(
        "access.log",
        "%s EXPORT admin=%s table=%s records=%d ip=%s"
        % ("SECURITY ALERT: SUSPICIOUS BULK" if status == "SUSPICIOUS"
           else "NORMAL", admin_id, table_name, count, ip_address)
    )
    return status


def get_user_privacy_alerts(user_id):
    alerts = []

    consent_events = q("""
        SELECT id, user_id, purpose, action, timestamp
        FROM consent_audit
        WHERE user_id = ?
        ORDER BY id DESC
    """, (user_id,))

    for event in consent_events:
        action = event["action"].upper()
        alerts.append({
            "id": "CONSENT-" + str(event["id"]),
            "type": "CONSENT_CHANGE",
            "severity": "INFO",
            "title": "Consent " + action.title(),
            "message": "Your consent for '" + event["purpose"] +
                       "' was " + action.lower() + ".",
            "timestamp": event["timestamp"],
            "details": {
                "purpose": event["purpose"],
                "action": event["action"]
            }
        })

    export_events = q("""
        SELECT id, admin_id, table_name, records_exported,
               status, event_time
        FROM export_security_events
        WHERE status = 'SUSPICIOUS'
        ORDER BY id DESC
    """)

    for event in export_events:
        alerts.append({
            "id": "EXPORT-" + str(event["id"]),
            "type": "SUSPICIOUS_EXPORT",
            "severity": "HIGH",
            "title": "Suspicious Bulk Export Detected",
            "message": "A suspicious export of " +
                       str(event["records_exported"]) +
                       " records was detected from the " +
                       event["table_name"] + " table.",
            "timestamp": event["event_time"],
            "details": {
                "admin_id": event["admin_id"],
                "table_name": event["table_name"],
                "records_exported": event["records_exported"]
            }
        })

    alerts.sort(key=lambda item: item["timestamp"], reverse=True)
    return alerts


def get_retention_summary():
    summary = {
        "database": "retention_test.db",
        "available": False,
        "total_review_notices": 0,
        "status_counts": {},
        "message": ""
    }

    if not os.path.exists(RETENTION_DB):
        summary["message"] = "Retention test database not found."
        return summary

    try:
        con = sqlite3.connect(RETENTION_DB)
        con.row_factory = sqlite3.Row

        table = con.execute("""
            SELECT name FROM sqlite_master
            WHERE type = 'table' AND name = 'retention_notices'
        """).fetchone()

        if not table:
            summary["message"] = "Retention notices table not found."
            con.close()
            return summary

        summary["available"] = True
        summary["total_review_notices"] = con.execute(
            "SELECT COUNT(*) FROM retention_notices"
        ).fetchone()[0]

        columns = [
            row["name"] for row in
            con.execute("PRAGMA table_info(retention_notices)").fetchall()
        ]

        status_column = next(
            (col for col in columns
             if "status" in col.lower() or "state" in col.lower()),
            None
        )

        if status_column:
            rows = con.execute(
                'SELECT "' + status_column + '", COUNT(*) '
                'FROM retention_notices GROUP BY "' + status_column + '"'
            ).fetchall()
            summary["status_counts"] = {
                str(row[0]): row[1] for row in rows
            }

        summary["message"] = (
            "Retention review notices retrieved. These notices indicate "
            "records eligible for review, not automatic deletion."
        )
        con.close()

    except sqlite3.Error as error:
        summary["message"] = "Retention information unavailable: " + str(error)

    return summary


def get_erasure_summary():
    certificates = get_certificates()
    return {
        "certificate_directory": "erasure_certificates",
        "available": True,
        "certificate_count": len(certificates),
        "message": (
            "Certificate files counted. Their presence alone does not prove "
            "complete data erasure, especially when backups remain."
        )
    }


def get_data_mapping(user_id):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", user_id):
        return None

    filename = "data_map_" + user_id + ".json"
    filepath = os.path.join(HERE, filename)

    if os.path.isfile(filepath):
        with open(filepath, "r", encoding="utf-8") as file:
            data = json.load(file)
    else:
        try:
            data = map_user_data(user_id)
        except ValueError:
            return None

    database_locations = data.get("database_locations", [])
    file_locations = data.get("file_locations", [])

    data["summary"] = {
        "database_tables": len(database_locations),
        "database_records": sum(
            int(item.get("record_count", 0))
            for item in database_locations
        ),
        "files_found": len(file_locations),
        "file_matches": sum(
            int(item.get("match_count", 0))
            for item in file_locations
        )
    }
    return data


def _mask_email(value):
    text = str(value or "")
    if "@" not in text:
        return text
    local, domain = text.split("@", 1)
    prefix = local[:2] if len(local) >= 2 else local[:1]
    return f"{prefix}***@{domain}"


def get_database_explorer(table="users", search="", limit=25):
    table_specs = {
        "users": {
            "columns": ["id", "name", "city", "pincode", "created_at"],
            "search_cols": ["id", "name", "city"],
            "order_by": "id ASC",
        },
        "orders": {
            "columns": ["id", "user_id", "item", "amount", "status", "ship_address", "created_at"],
            "search_cols": ["user_id", "item", "status", "ship_address"],
            "order_by": "id DESC",
        },
        "tickets": {
            "columns": ["id", "user_id", "subject", "created_at"],
            "search_cols": ["user_id", "subject"],
            "order_by": "id DESC",
        },
        "marketing_list": {
            "columns": ["name", "email", "segment"],
            "search_cols": ["name", "email", "segment"],
            "order_by": "rowid DESC",
        },
        "consent_records": {
            "columns": ["id", "user_id", "purpose", "status", "updated_at"],
            "search_cols": ["user_id", "purpose", "status"],
            "order_by": "id DESC",
        },
        "consent_audit": {
            "columns": ["id", "user_id", "purpose", "action", "timestamp"],
            "search_cols": ["user_id", "purpose", "action"],
            "order_by": "id DESC",
        },
        "export_security_events": {
            "columns": ["id", "admin_id", "table_name", "records_exported", "status", "event_time"],
            "search_cols": ["admin_id", "table_name", "status"],
            "order_by": "id DESC",
        },
    }

    if table not in table_specs:
        raise ValueError("Invalid table selected")

    spec = table_specs[table]
    cols_sql = ", ".join(spec["columns"])
    search_text = (search or "").strip()
    limit = max(1, min(int(limit), 100))

    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    try:
        table_counts = {}
        for name in table_specs:
            table_counts[name] = con.execute(
                f"SELECT COUNT(*) FROM {name}"
            ).fetchone()[0]

        where_sql = ""
        args = []
        if search_text:
            like = f"%{search_text}%"
            clauses = [f"CAST({c} AS TEXT) LIKE ?" for c in spec["search_cols"]]
            where_sql = " WHERE " + " OR ".join(clauses)
            args = [like] * len(clauses)

        total_matching = con.execute(
            f"SELECT COUNT(*) FROM {table}{where_sql}", args
        ).fetchone()[0]

        rows = [
            dict(r)
            for r in con.execute(
                f"SELECT {cols_sql} FROM {table}{where_sql} "
                f"ORDER BY {spec['order_by']} LIMIT ?",
                args + [limit],
            ).fetchall()
        ]
    finally:
        con.close()

    if table == "marketing_list":
        for row in rows:
            row["email"] = _mask_email(row.get("email"))

    return {
        "database": "shop.db",
        "table": table,
        "table_counts": table_counts,
        "columns": spec["columns"],
        "rows": rows,
        "total_matching": total_matching,
    }


def generate_regulator_report():
    consent_summary = q("""
        SELECT status, COUNT(*) AS total
        FROM consent_records GROUP BY status
    """)

    consent_audit_count = q(
        "SELECT COUNT(*) AS total FROM consent_audit"
    )[0]["total"]

    export_summary = q("""
        SELECT status, COUNT(*) AS total,
               SUM(records_exported) AS records
        FROM export_security_events GROUP BY status
    """)

    suspicious_exports = q("""
        SELECT COUNT(*) AS total
        FROM export_security_events WHERE status = 'SUSPICIOUS'
    """)[0]["total"]

    return {
        "report_name": "DataGardian Privacy Governance Report",
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "consent_management": {
            "status": "ACTIVE",
            "consent_status_summary": consent_summary,
            "total_audit_events": consent_audit_count
        },
        "audit_integrity": verify_consent_audit(),
        "export_security": {
            "status": "ACTIVE",
            "bulk_export_threshold": BULK_EXPORT_THRESHOLD,
            "export_summary": export_summary,
            "suspicious_export_count": suspicious_exports
        },
        "retention_management": get_retention_summary(),
        "data_erasure": get_erasure_summary(),
        "report_scope": [
            "This report summarizes locally available demonstration data.",
            "Retention notices identify records for review, not automatic deletion.",
            "Certificate counts do not prove complete data erasure.",
            "The report is a demonstration governance report, not a legal compliance certification."
        ]
    }


class H(BaseHTTPRequestHandler):

    def is_authorized_admin(self):
        expected_token = (
            os.environ.get("DATAGARDIAN_ADMIN_TOKEN", "")
            or os.environ.get("PRIVASCOPE_ADMIN_TOKEN", "")
        )
        if not expected_token:
            return False

        header_token = self.headers.get("X-Admin-Token", "").strip()
        auth_header = self.headers.get("Authorization", "").strip()
        bearer_token = ""
        if auth_header.lower().startswith("bearer "):
            bearer_token = auth_header[7:].strip()

        provided = header_token or bearer_token
        return bool(provided) and hmac.compare_digest(provided, expected_token)

    def out(self, code, obj):
        b = json.dumps(obj, indent=2).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def serve_frontend(self, filename):
        allowed_files = {
            "index.html": "text/html; charset=utf-8",
            "style.css": "text/css; charset=utf-8",
            "script.js": "application/javascript; charset=utf-8",
            "logo.svg": "image/svg+xml; charset=utf-8"
        }

        if filename not in allowed_files:
            return self.out(404, {"error": "File not found"})

        filepath = os.path.join(FRONTEND, filename)
        if not os.path.isfile(filepath):
            return self.out(404, {"error": "Frontend file not found"})

        with open(filepath, "rb") as file:
            content = file.read()

        self.send_response(200)
        self.send_header("Content-Type", allowed_files[filename])
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/":
            return self.serve_frontend("index.html")

        if path in ("/index.html", "/style.css", "/script.js", "/logo.svg"):
            return self.serve_frontend(path.lstrip("/"))

        p = path.strip("/").split("/")
        params = parse_qs(parsed.query)

        if p[:2] == ["api", "users"] and len(p) == 3:
            if not self.is_authorized_admin():
                return self.out(401, {"error": "Authentication required"})
            r = q("SELECT * FROM users WHERE id=?", (p[2],))
            log("access.log", "admin=staff_1 GET /api/users/%s rows=%d"
                % (p[2], len(r)))
            return self.out(200, r[0] if r else {})

        if p[:2] == ["api", "orders"] and len(p) == 3:
            if not self.is_authorized_admin():
                return self.out(401, {"error": "Authentication required"})
            return self.out(
                200, q("SELECT * FROM orders WHERE user_id=?", (p[2],))
            )

        if p == ["api", "admin", "export"]:
            if not self.is_authorized_admin():
                return self.out(401, {"error": "Authentication required"})
            table = params.get("table", ["users"])[0]
            if table not in ("users", "orders", "tickets"):
                return self.out(400, {"error": "Invalid table"})

            records = q("SELECT * FROM " + table)
            status = record_export(
                "staff_9", table, len(records), self.client_address[0]
            )

            if status == "SUSPICIOUS":
                print("[SECURITY ALERT] Bulk export detected!",
                      "Table:", table, "Records:", len(records))

            return self.out(200, records)

        if p[:3] == ["api", "privacy", "consent"] and len(p) == 4:
            return self.out(200, {
                "user_id": p[3],
                "consents": get_consents(p[3])
            })

        if p == ["api", "privacy", "users"]:
            users = q("SELECT id, name, city FROM users ORDER BY id ASC")
            return self.out(200, {
                "total": len(users),
                "users": users
            })

        if p == ["api", "privacy", "database"]:
            table = params.get("table", ["users"])[0]
            search = params.get("search", [""])[0]
            try:
                limit = int(params.get("limit", ["25"])[0])
                return self.out(200, get_database_explorer(table, search, limit))
            except (ValueError, sqlite3.Error) as error:
                return self.out(400, {"error": str(error)})

        if p[:3] == ["api", "privacy", "alerts"] and len(p) == 4:
            alerts = get_user_privacy_alerts(p[3])
            return self.out(200, {
                "user_id": p[3],
                "total_alerts": len(alerts),
                "alerts": alerts
            })

        if p[:3] == ["api", "privacy", "data-map"] and len(p) == 4:
            try:
                mapping = get_data_mapping(p[3])
            except (OSError, json.JSONDecodeError) as error:
                return self.out(500, {"error": str(error)})

            if mapping is None:
                return self.out(404, {"error": "Mapping file not found"})
            return self.out(200, mapping)

        # Preview erasure operation against its isolated demo database.
        if p[:4] == ["api", "privacy", "erasure", "preview"] and len(p) == 6:
            action, user_id = p[4], p[5]
            try:
                result = preview_user_data(user_id, action)
                return self.out(200, result)
            except (ValueError, OSError, sqlite3.Error) as error:
                return self.out(400, {"error": str(error)})

        if p == ["api", "privacy", "erasure", "certificates"]:
            return self.out(200, {
                "total": len(get_certificates()),
                "certificates": get_certificates()
            })

        if p[:4] == ["api", "privacy", "erasure", "certificate"] and len(p) == 5:
            filename = p[4]
            if filename != os.path.basename(filename) or not filename.endswith(".json"):
                return self.out(400, {"error": "Invalid filename"})

            filepath = os.path.join(CERT_DIR, filename)
            if not os.path.isfile(filepath):
                return self.out(404, {"error": "Certificate not found"})

            with open(filepath, "r", encoding="utf-8") as file:
                return self.out(200, json.load(file))

        if p == ["api", "privacy", "regulator-report"]:
            return self.out(200, generate_regulator_report())

        if p == ["api", "privacy", "export-alerts"]:
            alerts = q("""
                SELECT * FROM export_security_events
                WHERE status = 'SUSPICIOUS' ORDER BY id DESC
            """)
            return self.out(200, {
                "total_alerts": len(alerts),
                "alerts": alerts
            })

        if p == ["api", "privacy", "export-history"]:
            history = q("""
                SELECT * FROM export_security_events ORDER BY id DESC
            """)
            return self.out(200, {
                "total_exports": len(history),
                "history": history
            })

        if p == ["api", "privacy", "verify-audit"]:
            return self.out(200, verify_consent_audit())

        return self.out(404, {"error": "not found"})

    def do_POST(self):
        p = urlparse(self.path).path.strip("/").split("/")

        if p == ["api", "privacy", "erasure", "execute"]:
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 10000:
                    return self.out(400, {"error": "Invalid request body"})

                data = json.loads(self.rfile.read(length).decode("utf-8"))
                user_id = str(data.get("user_id", ""))
                action = str(data.get("action", ""))
                confirmed = data.get("confirmed") is True

                if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", user_id):
                    return self.out(400, {"error": "Invalid user ID"})

                if action not in ("delete", "anonymise"):
                    return self.out(400, {"error": "Invalid erasure action"})

                if not confirmed:
                    return self.out(400, {
                        "error": "Explicit confirmation is required"
                    })

                certificate = erase_user_data(user_id, action)
                log(
                    "app.log",
                    "DEMO ERASURE action=%s user=%s status=%s"
                    % (action, user_id, certificate["status"])
                )

                return self.out(200, {
                    "status": "success",
                    "message": "Demo erasure operation completed.",
                    "certificate": certificate
                })

            except (ValueError, OSError, sqlite3.Error, json.JSONDecodeError) as error:
                return self.out(400, {"error": str(error)})

        if p[:3] == ["api", "marketing", "send"] and len(p) == 4:
            if not self.is_authorized_admin():
                return self.out(401, {"error": "Authentication required"})
            user_id = p[3]
            r = q("SELECT * FROM users WHERE id=?", (user_id,))

            if not r:
                return self.out(404, {"error": "User not found"})

            if not check_consent(user_id, "marketing_sms"):
                log("app.log",
                    "BLOCKED marketing_sms user=%s consent_not_granted"
                    % user_id)
                return self.out(403, {
                    "status": "blocked",
                    "message": "Marketing SMS blocked. "
                               "User has not granted consent."
                })

            log("app.log",
                "INFO marketing_sms_sent user=%s name=%s phone=%s"
                % (user_id, r[0]["name"], r[0]["phone"]))

            return self.out(200, {
                "status": "success",
                "sent_to": r[0]["phone"],
                "message": "Festive offer for you!"
            })

        return self.out(404, {"error": "not found"})

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    initialize_consent()
    initialize_export_monitor()

    print("DataGardian Privacy Engine Initialized")
    print("Consent Management: ACTIVE")
    print("Bulk Export Detection: ACTIVE")
    print("Consent Audit Verification: ACTIVE")
    print("User Privacy Alerts: ACTIVE")
    print("Data Mapping API: ACTIVE")
    print("Data Erasure Demo API: ACTIVE")
    print("Regulator Report Generation: ACTIVE")
    print("Frontend: ACTIVE")
    port = int(os.environ.get("PORT", "8000"))
    print(f"Open dashboard at http://localhost:{port}")

    ThreadingHTTPServer(("0.0.0.0", port), H).serve_forever()
