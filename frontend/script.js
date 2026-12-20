
const API = "/api";
const $ = id => document.getElementById(id);

function escapeHTML(value) {
    return String(value ?? "").replace(/[&<>"']/g, char => ({
        "&": "&amp;", "<": "&lt;", ">": "&gt;",
        '"': "&quot;", "'": "&#039;"
    })[char]);
}

function showToast(message) {
    const toast = $("toast");
    if (!toast) return;
    toast.textContent = message;
    toast.classList.add("show");
    setTimeout(() => toast.classList.remove("show"), 2800);
}

async function apiGet(path) {
    const response = await fetch(API + path);
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "API request failed.");
    return data;
}

async function apiPost(path, body) {
    const response = await fetch(API + path, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body)
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "API request failed.");
    return data;
}

function showPage(pageId) {
    document.querySelectorAll(".page").forEach(page =>
        page.classList.toggle("active", page.id === pageId)
    );
    document.querySelectorAll(".nav-link").forEach(button =>
        button.classList.toggle("active", button.dataset.page === pageId)
    );

    const titles = {
        overview: ["Dashboard Overview", "Monitor your privacy governance activities."],
        consent: ["Consent Management", "View recorded consent preferences and history."],
        alerts: ["Privacy Alerts", "Monitor consent activity and security events."],
        mapping: ["Data Mapping", "Explore user data storage locations."],
        erasure: ["Data Erasure", "Preview and manage data erasure and anonymisation."],
        retention: ["Retention Management", "Review records eligible for retention review."],
        security: ["Security Monitoring", "Monitor administrative export activity."],
        reports: ["Regulator Reports", "Generate consolidated privacy governance reports."],
        database: ["Database Records", "Inspect live SQLite tables and verify erasure updates."]
    };

    $("page-title").textContent = titles[pageId][0];
    $("page-subtitle").textContent = titles[pageId][1];

    if (pageId === "overview") loadOverview();
    if (pageId === "consent") loadConsent();
    if (pageId === "alerts") loadAlerts();
    if (pageId === "mapping") loadMapping();
    if (pageId === "erasure") {
        prepareErasurePage();
        loadCertificates();
    }
    if (pageId === "retention") loadRetention();
    if (pageId === "security") loadSecurity();
    if (pageId === "database") loadDatabase();
}

document.querySelectorAll(".nav-link").forEach(button =>
    button.addEventListener("click", () => showPage(button.dataset.page))
);
document.querySelectorAll("[data-goto]").forEach(button =>
    button.addEventListener("click", () => showPage(button.dataset.goto))
);

async function loadOverview() {
    try {
        const report = await apiGet("/privacy/regulator-report");
        $("stat-consents").textContent = report.consent_management.total_audit_events;
        $("stat-alerts").textContent = report.export_security.suspicious_export_count;
        $("stat-retention").textContent = report.retention_management.total_review_notices;
        $("stat-erasure").textContent = report.data_erasure.certificate_count;
        displayAuditResult(report.audit_integrity);
    } catch (error) {
        $("audit-result").textContent = "Backend connection failed";
        showToast(error.message);
    }

    try {
        const data = await apiGet("/privacy/alerts/user_402");
        renderAlertsTable(data.alerts, $("overview-alerts"), true);
    } catch (error) {
        $("overview-alerts").textContent = error.message;
    }
}

function displayAuditResult(result) {
    const element = $("audit-result");
    if (result.valid) {
        element.innerHTML = '<span class="status-dot"></span><span>Audit chain verified successfully — ' +
            escapeHTML(result.total_records) + ' records checked.</span>';
    } else {
        element.innerHTML = '<span class="pill high">Verification failed</span><span>' +
            escapeHTML(result.message) + '</span>';
    }
}

async function verifyAudit() {
    try {
        const result = await apiGet("/privacy/verify-audit");
        displayAuditResult(result);
        showToast(result.valid ? "Audit chain verified." : "Audit verification failed.");
    } catch (error) {
        showToast(error.message);
    }
}

function renderAlertsTable(alerts, container, compact = false) {
    if (!alerts || alerts.length === 0) {
        container.innerHTML = '<p class="muted">No privacy alerts found.</p>';
        return;
    }

    if (compact) {
        container.innerHTML = `
            <table><thead><tr><th>Alert</th><th>Severity</th><th>Time</th></tr></thead>
            <tbody>${alerts.slice(0, 5).map(alert => `
                <tr>
                    <td>${escapeHTML(alert.title)}</td>
                    <td><span class="pill ${alert.severity === "HIGH" ? "high" : "info"}">${escapeHTML(alert.severity)}</span></td>
                    <td>${escapeHTML(alert.timestamp)}</td>
                </tr>`).join("")}
            </tbody></table>`;
        return;
    }

    container.innerHTML = alerts.map(alert => `
        <div class="alert-card">
            <h4>${escapeHTML(alert.title)}
                <span class="pill ${alert.severity === "HIGH" ? "high" : "info"}">${escapeHTML(alert.severity)}</span>
            </h4>
            <p>${escapeHTML(alert.message)}</p>
            <div class="alert-meta">
                <span>${escapeHTML(alert.type)}</span>
                <span>${escapeHTML(alert.timestamp)}</span>
            </div>
        </div>`).join("");
}

async function loadAlerts() {
    const userId = $("alert-user").value.trim();
    const container = $("alerts-data");
    if (!userId) {
        container.textContent = "Enter a user ID.";
        return;
    }
    container.innerHTML = '<p class="muted">Loading alerts...</p>';
    try {
        const data = await apiGet("/privacy/alerts/" + encodeURIComponent(userId));
        renderAlertsTable(data.alerts, container);
        showToast(data.total_alerts + " alerts loaded.");
    } catch (error) {
        container.textContent = error.message;
        showToast(error.message);
    }
}

async function loadConsent() {
    const userId = $("consent-user").value.trim();
    const container = $("consent-data");
    if (!userId) {
        container.textContent = "Enter a user ID.";
        return;
    }
    container.innerHTML = '<p class="muted">Loading consent information...</p>';
    try {
        const data = await apiGet("/privacy/consent/" + encodeURIComponent(userId));
        if (!data.consents || data.consents.length === 0) {
            container.innerHTML = '<p class="muted">No consent records found.</p>';
            return;
        }
        container.innerHTML = `
            <table>
                <thead><tr><th>Purpose</th><th>Status</th><th>Last Updated</th></tr></thead>
                <tbody>${data.consents.map(item => `
                    <tr>
                        <td>${escapeHTML(item.purpose)}</td>
                        <td><span class="pill ${item.status === "granted" ? "normal" : "high"}">${escapeHTML(item.status)}</span></td>
                        <td>${escapeHTML(item.updated_at)}</td>
                    </tr>`).join("")}
                </tbody>
            </table>`;
    } catch (error) {
        container.textContent = error.message;
        showToast(error.message);
    }
}

/* DATA MAPPING */

function prepareMappingPage() {
    $("mapping").innerHTML = `
        <div class="section-heading">
            <div><h2>Data Mapping</h2><p>Explore where any user's information is stored across SQLite tables, JSON files, and logs (user_001 – user_500).</p></div>
        </div>
        <div class="toolbar">
            <input id="mapping-user" list="user-suggestions" value="user_402" placeholder="Enter user ID (user_001 – user_500)">
            <button class="primary-btn" id="load-mapping">Load Data Map</button>
        </div>
        <div id="mapping-result"><article class="panel"><p class="muted">Enter a user ID and click Load Data Map.</p></article></div>
    `;
    $("load-mapping").addEventListener("click", loadMapping);
    $("mapping-user").addEventListener("keydown", event => {
        if (event.key === "Enter") loadMapping();
    });
}

async function loadMapping() {
    const userId = $("mapping-user").value.trim();
    const container = $("mapping-result");
    if (!userId) {
        container.innerHTML = '<article class="panel"><p class="muted">Enter a user ID.</p></article>';
        return;
    }
    container.innerHTML = '<article class="panel"><p class="muted">Loading data mapping...</p></article>';

    try {
        const data = await apiGet("/privacy/data-map/" + encodeURIComponent(userId));
        const summary = data.summary || {};

        const databaseRows = (data.database_locations || []).map(item => `
            <tr>
                <td>${escapeHTML(item.table)}</td>
                <td>${escapeHTML(item.record_count)}</td>
                <td>${escapeHTML([...new Set((item.records || []).flatMap(r => r.matched_fields || []))].join(", "))}</td>
            </tr>`).join("");

        const fileRows = (data.file_locations || []).map(item => `
            <tr>
                <td style="word-break:break-word">${escapeHTML(item.file)}</td>
                <td>${escapeHTML(item.match_count)}</td>
                <td><details><summary>View matched locations</summary><ul>
                    ${(item.matches || []).map(match => `<li>${escapeHTML(match.location || ("Line " + match.line_number))} — ${escapeHTML((match.matched_identifiers || []).join(", "))}</li>`).join("")}
                </ul></details></td>
            </tr>`).join("");

        container.innerHTML = `
            <div class="stats-grid">
                ${[
                    ["Database Tables", summary.database_tables, "Tables containing matching data"],
                    ["Database Records", summary.database_records, "Matching records identified"],
                    ["Files Found", summary.files_found, "Files containing matching data"],
                    ["File Matches", summary.file_matches, "Matching locations identified"]
                ].map(item => `<article class="stat-card"><div class="stat-top">${escapeHTML(item[0])}</div><h3>${escapeHTML(item[1] ?? 0)}</h3><small>${escapeHTML(item[2])}</small></article>`).join("")}
            </div>
            <article class="panel">
                <h3>Database Storage Locations</h3>
                <div class="table-wrap"><table>
                    <thead><tr><th>Database Table</th><th>Records</th><th>Matched Fields</th></tr></thead>
                    <tbody>${databaseRows || '<tr><td colspan="3">No database matches.</td></tr>'}</tbody>
                </table></div>
            </article>
            <article class="panel">
                <h3>File Storage Locations</h3>
                <div class="table-wrap"><table>
                    <thead><tr><th>File Path</th><th>Matches</th><th>Details</th></tr></thead>
                    <tbody>${fileRows || '<tr><td colspan="3">No file matches.</td></tr>'}</tbody>
                </table></div>
            </article>
            <article class="panel">
                <h3>Mapping Information</h3>
                <p class="muted">User ID: ${escapeHTML(data.user_id)}</p>
                <p class="muted">Mapping identifies storage locations; it does not copy or delete the data.</p>
            </article>`;
        showToast("Data mapping loaded successfully.");
    } catch (error) {
        container.innerHTML = `<article class="panel"><p class="muted">${escapeHTML(error.message)}</p></article>`;
        showToast(error.message);
    }
}

/* DATA ERASURE */

function prepareErasurePage() {
    const section = $("erasure");

    section.innerHTML = `
        <div class="section-heading">
            <div>
                <h2>Data Erasure Management</h2>
                <p>Preview personal data and perform live deletion or anonymisation in shop.db.</p>
            </div>
        </div>

        <article class="panel">
            <h3>Erasure Request</h3>
            <p class="muted">Enter a user ID and choose an action to inspect the records before execution.</p>

            <div class="toolbar">
                <input id="erasure-user" list="user-suggestions" value="user_402" placeholder="Enter user ID (user_001 – user_500)">
                <select id="erasure-action">
                    <option value="anonymise">Anonymise data</option>
                    <option value="delete">Delete data</option>
                </select>
                <button class="primary-btn" id="preview-erasure">Preview Request</button>
            </div>

            <div id="erasure-preview">
                <p class="muted">No preview generated yet.</p>
            </div>
        </article>

        <article class="panel">
            <div class="panel-heading">
                <div>
                    <h3>Erasure Certificates</h3>
                    <p>Recorded certificates from previous database and file operations.</p>
                </div>
                <button class="secondary-btn" id="refresh-certificates">Refresh</button>
            </div>
            <div id="erasure-certificates"><p class="muted">Loading certificates...</p></div>
        </article>

        <div class="warning-note">
            Deletion and anonymisation update the active demo SQLite database (shop.db) and issue an erasure certificate.
            Existing file backups and external systems are not automatically erased.
        </div>
    `;

    $("preview-erasure").addEventListener("click", previewErasure);
    $("refresh-certificates").addEventListener("click", loadCertificates);
}

async function previewErasure() {
    const userId = $("erasure-user").value.trim();
    const action = $("erasure-action").value;
    const container = $("erasure-preview");

    if (!userId) {
        showToast("Enter a user ID.");
        return;
    }

    container.innerHTML = '<p class="muted">Checking records...</p>';

    try {
        const data = await apiGet(
            "/privacy/erasure/preview/" + action + "/" + encodeURIComponent(userId)
        );

        container.innerHTML = `
            <div class="info-note">
                <h3>Preview Details</h3>
                <p><strong>User ID:</strong> ${escapeHTML(data.user_id)}</p>
                <p><strong>User:</strong> ${escapeHTML(data.user_name)}</p>
                <p><strong>Action:</strong> ${escapeHTML(data.action)}</p>
                <p><strong>Demo database:</strong> ${escapeHTML(data.database)}</p>
                <h3>Records to be processed</h3>
                <div class="stats-grid">
                    ${Object.entries(data.record_counts || {}).map(([key, value]) => `
                        <div class="stat-card">
                            <div class="stat-top">${escapeHTML(key)}</div>
                            <h3>${escapeHTML(value)}</h3>
                        </div>`).join("")}
                </div>
                <p><strong>Total records:</strong> ${escapeHTML(data.total_records)}</p>
                <button class="primary-btn" id="execute-erasure">Confirm and Execute ${action === "delete" ? "Deletion" : "Anonymisation"}</button>
            </div>
        `;

        $("execute-erasure").addEventListener("click", () =>
            executeErasure(data.user_id, data.action)
        );
        showToast("Erasure preview generated.");
    } catch (error) {
        container.innerHTML = `<p class="muted">${escapeHTML(error.message)}</p>`;
        showToast(error.message);
    }
}

async function executeErasure(userId, action) {
    const actionName = action === "delete" ? "DELETE" : "ANONYMISE";
    const confirmed = window.confirm(
        "Are you sure you want to " + actionName +
        " this user's data in the database?"
    );
    if (!confirmed) return;

    try {
        const result = await apiPost("/privacy/erasure/execute", {
            user_id: userId,
            action: action,
            confirmed: true
        });

        $("erasure-preview").innerHTML = `
            <div class="info-note">
                <h3>Operation Result</h3>
                <p><strong>Status:</strong> ${escapeHTML(result.status || "completed")}</p>
                <pre>${escapeHTML(JSON.stringify(result, null, 2))}</pre>
            </div>
        `;
        showToast("Erasure operation completed and database updated.");
        await loadUserSuggestions();
        await loadCertificates();
        await loadOverview();
    } catch (error) {
        showToast(error.message);
        $("erasure-preview").innerHTML =
            `<p class="muted">${escapeHTML(error.message)}</p>`;
    }
}

async function loadCertificates() {
    const container = $("erasure-certificates");
    if (!container) return;

    container.innerHTML = '<p class="muted">Loading certificates...</p>';

    try {
        const data = await apiGet("/privacy/erasure/certificates");
        const certificates = data.certificates || [];

        if (!certificates.length) {
            container.innerHTML = '<p class="muted">No certificates found.</p>';
            return;
        }

        container.innerHTML = `
            <p class="muted">Total certificates: ${escapeHTML(data.total ?? certificates.length)}</p>
            <div class="table-wrap">
                <table>
                    <thead><tr><th>Certificate</th><th>Action</th><th>Status</th><th>Timestamp</th><th>Details</th></tr></thead>
                    <tbody>
                        ${certificates.map(cert => `
                            <tr>
                                <td style="word-break:break-word">${escapeHTML(cert.certificate_id || cert.download_file || "Certificate")}</td>
                                <td>${escapeHTML(cert.action || "File operation")}</td>
                                <td>${escapeHTML(cert.status || "Recorded")}</td>
                                <td>${escapeHTML(cert.timestamp || "—")}</td>
                                <td>${escapeHTML(cert.download_file || "")}</td>
                            </tr>`).join("")}
                    </tbody>
                </table>
            </div>
            <p class="muted">The list can include earlier file-erasure and database certificates. A certificate records an operation; it does not prove removal from every backup or external system.</p>
        `;
    } catch (error) {
        container.innerHTML = `<p class="muted">${escapeHTML(error.message)}</p>`;
    }
}

/* RETENTION */

async function loadRetention() {
    const container = $("retention-data");
    container.innerHTML = '<p class="muted">Loading retention report...</p>';
    try {
        const report = await apiGet("/privacy/regulator-report");
        const data = report.retention_management;
        container.innerHTML = `
            <h3>Retention Review Summary</h3>
            <div class="stats-grid">
                <div class="stat-card"><div class="stat-top">Review Notices</div><h3>${escapeHTML(data.total_review_notices)}</h3><small>Total notices in test database</small></div>
                <div class="stat-card"><div class="stat-top">Database</div><h3 style="font-size:16px">Available</h3><small>${escapeHTML(data.database)}</small></div>
            </div>
            <p class="muted">${escapeHTML(data.message)}</p>
            <div class="info-note">${escapeHTML(JSON.stringify(data.status_counts))}</div>`;
    } catch (error) {
        container.textContent = error.message;
    }
}

/* SECURITY MONITORING */

async function loadSecurity() {
    const container = $("security-data");
    container.innerHTML = '<p class="muted">Loading export history...</p>';
    try {
        const data = await apiGet("/privacy/export-history");
        if (!data.history || data.history.length === 0) {
            container.innerHTML = '<p class="muted">No export events found.</p>';
            return;
        }
        container.innerHTML = `
            <table>
                <thead><tr><th>Admin</th><th>Table</th><th>Records</th><th>Status</th><th>Time</th></tr></thead>
                <tbody>${data.history.map(event => `
                    <tr>
                        <td>${escapeHTML(event.admin_id)}</td>
                        <td>${escapeHTML(event.table_name)}</td>
                        <td>${escapeHTML(event.records_exported)}</td>
                        <td><span class="pill ${event.status === "SUSPICIOUS" ? "high" : "normal"}">${escapeHTML(event.status)}</span></td>
                        <td>${escapeHTML(event.event_time)}</td>
                    </tr>`).join("")}
                </tbody>
            </table>`;
    } catch (error) {
        container.textContent = error.message;
        showToast(error.message);
    }
}

/* REGULATOR REPORT */

async function generateReport() {
    const container = $("report-data");
    container.innerHTML = '<p class="muted">Generating privacy report...</p>';
    try {
        const report = await apiGet("/privacy/regulator-report");
        container.innerHTML = `
            <div class="report-block">
                <h4>${escapeHTML(report.report_name)}</h4>
                <p class="muted">Generated: ${escapeHTML(report.generated_at)}</p>
            </div>
            ${Object.entries(report).filter(([key]) =>
                !["report_name", "generated_at", "report_scope"].includes(key)
            ).map(([key, value]) => `
                <div class="report-block">
                    <h4>${escapeHTML(key.replaceAll("_", " ").toUpperCase())}</h4>
                    <pre>${escapeHTML(JSON.stringify(value, null, 2))}</pre>
                </div>`).join("")}
            <div class="report-block">
                <h4>Report Scope and Limitations</h4>
                <ul>${(report.report_scope || []).map(item => `<li>${escapeHTML(item)}</li>`).join("")}</ul>
            </div>
            <button class="secondary-btn" id="download-report">Download JSON Report</button>
        `;

        $("download-report").addEventListener("click", () => {
            const file = new Blob([JSON.stringify(report, null, 2)], { type: "application/json" });
            const url = URL.createObjectURL(file);
            const link = document.createElement("a");
            link.href = url;
            link.download = "DataGardian_Regulator_Report.json";
            link.click();
            URL.revokeObjectURL(url);
        });
        showToast("Regulator report generated.");
    } catch (error) {
        container.textContent = error.message;
        showToast(error.message);
    }
}

async function loadDatabase() {
    const table = $("db-table") ? $("db-table").value : "users";
    const search = $("db-search") ? $("db-search").value.trim() : "";
    const container = $("database-data");
    if (!container) return;

    container.innerHTML = '<article class="panel"><p class="muted">Loading database records...</p></article>';

    try {
        const data = await apiGet(
            "/privacy/database?table=" + encodeURIComponent(table) +
            "&search=" + encodeURIComponent(search) + "&limit=25"
        );
        const counts = data.table_counts || {};
        const cols = data.columns || [];
        const rows = data.rows || [];

        const headerHtml = cols.map(c => `<th>${escapeHTML(c)}</th>`).join("") +
            (table === "users" ? "<th>Action</th>" : "");

        const bodyHtml = rows.length
            ? rows.map(row => `
                <tr>
                    ${cols.map(c => `<td>${escapeHTML(row[c] === null || row[c] === undefined ? "NULL" : row[c])}</td>`).join("")}
                    ${table === "users"
                        ? `<td><button class="text-btn erase-jump" data-userid="${escapeHTML(row.id)}">Erase / Anonymise</button></td>`
                        : ""}
                </tr>`).join("")
            : `<tr><td colspan="${cols.length + (table === "users" ? 1 : 0)}">No matching records in ${escapeHTML(table)}.</td></tr>`;

        container.innerHTML = `
            <div class="stats-grid">
                <article class="stat-card"><div class="stat-top"><span>Users</span></div><h3>${escapeHTML(counts.users ?? 0)}</h3><small>Active rows in users</small></article>
                <article class="stat-card"><div class="stat-top"><span>Orders</span></div><h3>${escapeHTML(counts.orders ?? 0)}</h3><small>Rows in orders</small></article>
                <article class="stat-card"><div class="stat-top"><span>Tickets</span></div><h3>${escapeHTML(counts.tickets ?? 0)}</h3><small>Rows in tickets</small></article>
                <article class="stat-card"><div class="stat-top"><span>Consent Records</span></div><h3>${escapeHTML(counts.consent_records ?? 0)}</h3><small>Rows in consent_records</small></article>
            </div>
            <article class="panel">
                <div class="panel-heading">
                    <div>
                        <h3>Table: ${escapeHTML(data.table)}</h3>
                        <p>Showing ${escapeHTML(rows.length)} of ${escapeHTML(data.total_matching)} matching records in ${escapeHTML(data.database)}</p>
                    </div>
                </div>
                <div class="table-wrap">
                    <table>
                        <thead><tr>${headerHtml}</tr></thead>
                        <tbody>${bodyHtml}</tbody>
                    </table>
                </div>
            </article>
        `;

        container.querySelectorAll(".erase-jump").forEach(btn => {
            btn.addEventListener("click", () => {
                showPage("erasure");
                const input = $("erasure-user");
                if (input) {
                    input.value = btn.dataset.userid;
                    previewErasure();
                }
            });
        });
    } catch (error) {
        container.innerHTML = `<article class="panel"><p class="muted">${escapeHTML(error.message)}</p></article>`;
        showToast(error.message);
    }
}

/* EVENT LISTENERS */

$("refresh-overview").addEventListener("click", loadOverview);
$("verify-audit").addEventListener("click", verifyAudit);
$("load-consent").addEventListener("click", loadConsent);
$("load-alerts").addEventListener("click", loadAlerts);
$("load-security").addEventListener("click", loadSecurity);
$("generate-report").addEventListener("click", generateReport);
if ($("load-database")) {
    $("load-database").addEventListener("click", loadDatabase);
}
if ($("db-table")) {
    $("db-table").addEventListener("change", loadDatabase);
}
if ($("db-search")) {
    $("db-search").addEventListener("keydown", event => {
        if (event.key === "Enter") loadDatabase();
    });
}

async function loadUserSuggestions() {
    const datalist = $("user-suggestions");
    if (!datalist) return;
    try {
        const data = await apiGet("/privacy/users");
        datalist.innerHTML = (data.users || [])
            .map(u => `<option value="${escapeHTML(u.id)}">${escapeHTML(u.name)} (${escapeHTML(u.city || "")})</option>`)
            .join("");
    } catch (_) {
        // Suggestions are optional enhancement.
    }
}

prepareMappingPage();
loadUserSuggestions();
loadOverview();
