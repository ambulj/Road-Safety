# RoadSaathi

> **A road repair isn't done until a bus has seen it.**  
> Theme: **Protecting Two-Wheeler Riders and Pedestrians** · Edge-AI & WebGIS Road Intelligence Platform (**Version 3.0.0**)

---

## 1. Theme & Problem

In 2024, **two-wheeler occupants (46.2%)** and **pedestrians (20.6%)** together accounted for more than two-thirds of road deaths in India, and **66.1%** of deaths were among people aged 18–45. Pothole-related deaths rose from **1,555 (2020)** to **2,385 (2024)** *(MoRTH figures given in Parliament, reported by PTI, Feb 2026)*.

Road hazards are often discovered late, and repairs can be closed on paper without anyone re-checking the spot. **RoadSaathi** focuses on bus corridors, school-zone crossings, night hours, and monsoon waterlogging so riders and pedestrians get safer roads sooner — with proof.

---

## 2. Solution Overview: Proof of Repair, Not a Closed Ticket

Public buses carry cameras and GPS on their regular routes to run one closed loop:

1. **Capture** — Bus cameras record the road with GPS and timestamp.
2. **Detect** — On-board AI finds potholes, fatigue cracking, waterlogging, and faded/damaged crossings.
3. **Rank** — Severity, weather, traffic, and nearby school zones/crossings set priority (Dynamic RPI).
4. **Repair** — Work order goes to the road team with location and image evidence.
5. **Verify** — A later bus pass at the same GPS closes the case or keeps it open and returns to Step 3.

**Built for:** PWD, municipal control rooms, traffic police, and public bus operators (STUs).

| Question | Complaint Apps | Manual Inspection | Fixed CCTV | RoadSaathi |
| :--- | :--- | :--- | :--- | :--- |
| **Who finds the hazard?** | A citizen, if they report | Field staff on visits | Only within camera view | Buses on their routes |
| **How often is it seen?** | Once | Periodic | Continuous, one spot | Each covering trip |
| **What ranks it?** | Order of complaints | Officer judgement | Not designed for it | Severity & nearby crossings |
| **Is the repair checked?** | Depends on follow-up | Needs another visit | Only if in view | Later bus pass at same GPS |

---

## 3. How It Works & Technical Architecture

```text
ON THE BUS                              SERVER                              USERS
Camera + GPS                            FastAPI ingestion                   React + MapLibre map
YOLOv8 on Rockchip RK3588       ──▶     Location clustering (DBSCAN)  ──▶   Priority list (Dynamic RPI)
Face & plate blur (DPDP 2023)           SQLite / PostgreSQL + PostGIS       Work orders & incidents
Local buffer for weak network           Re-verification logic               Evidence with SHA-256 checksum
```

### Core Platform Capabilities (v3.0)
- **Dual Spatial Engine:** SQLite WAL fallback for local demos and PostgreSQL 16 + PostGIS 3.4 (`ST_ClusterDBSCAN` with GiST indexing) for production.
- **Edge NPU & Telematics (`edge/`):** Zero-copy RK3588 C++ RKNN2 pipeline with x86/Windows mock fallback, INT8 ONNX plate OCR (<150MB VRAM), AIS-140 / NMEA GPS parser with 200ms IMU impact time-lock, and 50MB JSONL offline ring buffer with depot Wi-Fi burst sync.
- **Privacy by Design:** Face and routine plate blurring plus salted SHA-256 pseudonymization to support **DPDP Act 2023** obligations.
- **Strict Domain Separation:** Civil pavement work orders (`DBDistressCluster`) are cleanly separated from traffic safety incidents (`DBTrafficIncident`), with SHA-256 tamper-evident evidence (`/api/evidence`).
- **v3.1 Theme-Deepening Capabilities (`Protecting Two-Wheeler Riders & Pedestrians`):**
  - Dedicated **Rider & Pedestrian Safety** console (`/rider-safety`, shortcut `6`) backed by `/api/v31/*`.
  - Separate **Rider Balance Risk (0–100)** score weighted for pothole depth, waterlogging, cracking, night hours, rain, and school-zone proximity.
  - Strict **≥3 independent bus passes** Work Order dispatch gate (admin override only, role-checked).
  - **Proof of Repair** state machine: `OPEN → DISPATCHED → CLAIMED_REPAIRED → REPASS_CHECK → VERIFIED_CLOSED` (or `REOPENED` if the hazard persists).
  - **Hard-Negative Triage:** Suspected false positives (`shadow`, `puddle`, `tar_patch`, `manhole`, `blocked_view`) are flagged as `NEEDS_REVIEW` instead of silently dropped.
  - **DPDP-Compliant Behaviour Change Scorecards:** Aggregate corridor-level helmet %, night headlight %, and crossing yield % for the 18–45 commuter cohort — zero individual rider tracking, 30-day raw-spool auto-purge note.
  - **Weekly Verified-Hazard Reports:** One-click CSV download (`/api/v31/reports/weekly.csv`) and printable HTML/PDF view (`/api/v31/reports/weekly.html`).
  - **Model Evaluation CLI & Edge Toggle:** `backend/scripts/evaluate_models.py` (JSON + Markdown reports with day/night/rain splits) and `edge/v31_config.py`.
  - **Month 1 Capture Tagging:** Night / Monsoon / School Zone dataset tags inside Mobile Dashcam view.
- **Prioritization Formula:**
  $$\text{RPI}_{\text{dynamic}} = \min\left(100,\; \text{RPI}_{\text{base}} \times M_{\text{weather}} \times M_{\text{traffic}} \times M_{\text{deterioration}}\right)$$

---

## 4. Setup & Run

Requires **Python 3.10+** and **Node.js 18+**.

### Option A — One-Click Launch (Windows)
Double-click **`run_roadsaathi.bat`** (or run **`run_roadsaathi.ps1`** in PowerShell).

### Option B — Manual Launch

```bash
# Terminal 1 — Backend
cd backend
python -m venv venv
venv\Scripts\activate            # Linux/macOS: source venv/bin/activate
pip install -r requirements.txt
python scripts/reset_and_seed_ground_truth.py   # loads demo data
python run_backend.py

# Terminal 2 — Frontend
cd frontend
npm install
npm run dev
```

- **Dashboard:** http://localhost:5173
- **API Docs (Swagger):** http://127.0.0.1:8000/docs

### Keyboard Shortcuts
| Key | View / Action |
| :---: | :--- |
| `1` – `7` | Command Center · Safety Incidents · Road Memory · Edge AI Analytics · Fleet Nodes · Work Orders · Civic Ingestion |
| `T` / `S` | Toggle Dark/Light Theme · Collapse/Expand Sidebar |
| `Ctrl + K` / `?` | Open Global Command Palette |

---

## 5. Data, Hardware & Cost

- **Datasets:** Roboflow Universe pothole, zebra crossing, and Indian road datasets (CC BY 4.0).
- **Per-bus hardware estimate (₹35,000–55,000):**
  - RK3588 compute board: ₹18,000–28,000
  - Cameras: ₹5,000–9,000
  - GPS and 4G: ₹5,000–8,000
  - Storage, enclosure, power: ₹7,000–10,000
- **Pilot estimate:** 1 city, 10 buses, 3 months (~₹3.5–5.5 lakh hardware, excluding installation, data, server, and staff time).

---

## 6. Model Results & Known Failure Modes

| Model | Precision | Recall | mAP@50 |
| :--- | :---: | :---: | :---: |
| **Pothole detector** *(team-reported, 26,000+ images)* | 94% | not reported | not reported |
| **Zebra crossing detector** | 98% | 99% | 99% |

- **Known failure modes:** Shadows, puddles, tar patches, manholes, and blocked views. Alerts are confirmed by repeat bus passes or human review before a work order is issued.
- **Pilot targets (proposed, to be tested against Month 1 baseline):**
  - Time to verified repair: **≥30% lower than baseline**
  - Repairs that hold (passing re-check): **≥80%**
  - Alert quality (human-confirmed): **≥80%**
  - School crossing coverage (weekly): **≥90%**

---

## 7. Roadmap

| When | Work | Exit Check |
| :--- | :--- | :--- |
| Month 1 | Baseline, route footage, night & monsoon labels | Published test set and failures |
| Month 2 | Retrain; install on 10 buses | Alert quality reviewed |
| Months 3–4 | Live pilot with road team | Time to verified repair |
| Month 5+ | District rollout if targets hold | Agency sign-off |

See [docs/PITCH_SUMMARY.md](docs/PITCH_SUMMARY.md) for the full 10-slide presentation breakdown and [.planning/ROADMAP.md](.planning/ROADMAP.md) for project planning.

---

## 8. Repository Structure

```text
Road-Safety/
├── backend/              # FastAPI API, spatial clustering, dual SQLite/PostGIS storage, tests
├── edge/                 # RK3588 C++ RKNN2 pipeline, INT8 ANPR, AIS-140 parser, ring buffer
├── frontend/             # React 18 + TypeScript + Vite + MapLibre GL dashboard
├── docs/                 # Pitch summary & presentation reference
├── .planning/            # GSD project definition, requirements, roadmap, state
├── docker-compose.yml    # Containerized deployment stack
├── run_roadsaathi.bat    # One-click Windows CMD launcher
└── run_roadsaathi.ps1    # One-click Windows PowerShell launcher
```

---

## 9. Demo, Code & Team

- **Demo Video:** https://youtu.be/J3cxC7zBoOA
- **Repository:** https://github.com/ambulj/Road-Safety
- **Original Prototype:** https://github.com/ambulj/roads
- **Team RoadSaathi:** Computer Vision (YOLOv8) · Edge Systems (RK3588 & GPS) · Backend & GIS (FastAPI, PostGIS, Clustering) · Dashboard (React & MapLibre)

---

## 10. Compliance

Developed in alignment with India's **Digital Personal Data Protection (DPDP) Act 2023**, **Motor Vehicles Act 1988**, **MoRTH AIS-140**, and **IRC:35 / IRC:82 / IRC:SP:20** standards.
