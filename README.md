# DataGuardian
### Smart Data Privacy, Protection & Governance System

**Protecting Data. Empowering Privacy.**

DataGuardian is a privacy governance and protection system designed to help organisations monitor, manage and protect personal data. It provides a centralised platform for consent management, personal data mapping, data erasure, retention monitoring, security alerts and privacy reporting.

## Project Overview

Personal information is often distributed across databases, log files, JSON files and backup systems. Managing consent, tracking personal data and handling deletion requests across these locations can be challenging.

DataGuardian addresses these challenges through a unified privacy management dashboard that demonstrates important data protection and governance operations.

## Key Features

### 1. Consent Management
- Manage user consent for specific purposes.
- Grant or withdraw consent.
- Maintain consent activity records.
- Verify audit log integrity using SHA-256 hash chaining.

### 2. Privacy Alerts
- Monitor consent-related activities.
- Identify suspicious data export activities.
- Display privacy-related alerts.

### 3. Personal Data Mapping
- Identify personal information stored in different locations.
- Map data across SQLite databases, JSON files and application logs.
- Provide a consolidated view of user data.

### 4. Data Erasure Management
- Preview anonymisation and deletion operations.
- Demonstrate anonymisation and deletion using separate demo databases.
- Generate erasure certificates.
- Maintain file backup records for the demonstration.

### 5. Data Retention Management
- Identify records eligible for retention review.
- Generate retention review notices.
- Display retention status.
- Support review without automatically deleting records.

### 6. Security Monitoring
- Monitor data export activities.
- Detect bulk exports exceeding a configurable threshold.
- Flag suspicious export activity for review.

### 7. Regulator Reports
- Generate consolidated privacy governance reports.
- Include consent, audit, retention, erasure and security information.
- Export reports in JSON format.

##  Technology Stack

| Component | Technology |
|---|---|
| Backend | Python |
| Frontend | HTML, CSS, JavaScript |
| Database | SQLite |
| Data Processing | Python JSON and file handling |
| Security | SHA-256 hashing |
| Server | Python HTTP Server |
| Deployment | Render |
| Version Control | Git and GitHub |

##  System Architecture

```text
              DataGuardian
                    |
          Privacy Management UI
                    |
             Python Backend
                    |
       ---------------------------
       |       |        |        |
    Consent  Data     Erasure  Security
   Management Mapping Management Monitoring
       |       |        |        |
       ---------------------------
                    |
             SQLite Database
                    |
        JSON Files / Logs / Backups
                    |
          Privacy Governance
                Reports
```

## Project Structure

```text
DataGuardian/
│
├── app.py
├── seed.py
├── consent.py
├── erasure.py
├── file_erasure.py
├── data_mapper.py
├── retention.py
├── render_start.py
├── requirements.txt
├── README.md
│
└── frontend/
    ├── index.html
    ├── style.css
    └── script.js
```

Additional databases, logs, certificates and generated demo data are created when the application runs.

## Installation and Setup

### Prerequisites
- Python 3.10 or later
- Git
- Web browser

### 1. Clone the repository

```bash
git clone <YOUR_GITHUB_REPOSITORY_URL>
cd DataGuardian
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

DataGuardian primarily uses Python standard library modules.

### 3. Run the application

```bash
python app.py
```

### 4. Open in your browser

```text
http://localhost:8000/
```

Follow the deployment-specific startup instructions when running the application on Render.

## Deployment

DataGuardian is designed for deployment as a Python Web Service on Render.

Deployment configuration:

- **Runtime:** Python 3
- **Build Command:** `pip install -r requirements.txt`
- **Start Command:** `python render_start.py`

The deployment startup script prepares synthetic demonstration data and starts the application using the port provided by the hosting platform.

## Security and Demonstration Scope

- Uses synthetic demonstration data.
- Demonstrates consent tracking and audit integrity verification.
- Uses separate demo databases for erasure operations.
- Retention notices indicate records eligible for review, not automatic deletion.
- Erasure certificates represent recorded demonstration operations and do not independently prove complete erasure.
- The project is an educational prototype and is not a legal compliance certification or a production-ready privacy management solution.

**Important:** Do not upload real personal information, passwords, credentials or confidential records to a publicly accessible demonstration deployment.

## Project Objective

The main objective of DataGuardian is to demonstrate how privacy governance operations can be brought together in one system, helping organisations understand where personal data is stored, manage user consent, monitor suspicious activities and support responsible data handling.

## Future Enhancements

- Role-based authentication and access control.
- Integration with real enterprise databases.
- Automated retention policy workflows.
- Advanced security monitoring.
- Support for additional data protection regulations.
- Detailed analytics and visual privacy reports.
- Secure and verifiable erasure workflows.

## Project Information

**Project Name:** DataGuardian

**Project Title:** Smart Data Privacy, Protection & Governance System

**Category:** Privacy Technology / Data Protection / Cybersecurity

**Purpose:** Hackathon Project

---

**DataGuardian — Protecting Data. Empowering Privacy.** 🛡️
