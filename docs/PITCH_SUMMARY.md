# RoadSaathi — Pitch Summary & Presentation Reference

> **Theme:** Protecting Two-Wheeler Riders and Pedestrians  
> **Tagline:** *A road repair isn't done until a bus has seen it.*  
> **Demo Video:** https://youtu.be/J3cxC7zBoOA  
> **Source Code:** https://github.com/ambulj/Road-Safety (original prototype: https://github.com/ambulj/roads)

---

## 1. Core Concept

Public buses find hazards that endanger two-wheeler riders and pedestrians, rank them, and re-check that each one is really fixed:

- **DETECT** — on the moving bus
- **PRIORITISE** — crossings and schools first
- **VERIFY** — on a later trip

---

## 2. Novelty: Proof of Repair, Not a Closed Ticket

Detection finds the hazard. Re-verification makes sure it stays open until it is gone.

| Question | Complaint Apps | Manual Inspection | Fixed CCTV | RoadSaathi |
| :--- | :--- | :--- | :--- | :--- |
| **Who finds the hazard?** | A citizen, if they report | Field staff on visits | Only within camera view | Buses on their routes |
| **How often is it seen?** | Once | Periodic | Continuous, one spot | Each covering trip |
| **What ranks it?** | Order of complaints | Officer judgement | Not designed for it | Severity and nearby crossings |
| **Is the repair checked?** | Depends on follow-up | Needs another visit | Only if in view | Later bus pass at same GPS |

**Why it matters:** A hazard marked "repaired" but still present keeps harming riders. Each case stays open with its location and images until a later pass shows it is gone, giving road agencies an auditable record.

---

## 3. The Problem: Who Gets Hurt, Where and When

In 2024, riders and pedestrians accounted for more than two-thirds of India's road deaths:

- **46.2%** — two-wheeler occupants' share of road deaths
- **20.6%** — pedestrians' share of road deaths
- **66.1%** — share of deaths among people aged 18–45

### Pothole-related Road Deaths in India (MoRTH / PTI, Feb 2026)

| Year | Deaths |
| :---: | :---: |
| 2020 | 1,555 |
| 2021 | 1,481 |
| 2022 | 1,856 |
| 2023 | 2,161 |
| 2024 | 2,385 |

**Focus areas:** Bus corridors, school-zone crossings, night hours, and monsoon waterlogging.

---

## 4. The Solution: One Loop from Road to Repair

Built for **PWD**, **municipal control rooms**, **traffic police**, and **bus operators**.

1. **Capture** — Bus cameras record the road with GPS and time
2. **Detect** — On-board AI finds potholes and other hazards
3. **Rank** — Severity and nearby crossings set priority
4. **Repair** — Work order goes to the road team
5. **Verify** — A later pass closes or keeps the case *(hazard still there? stays open and returns to Step 3)*

- **For riders:** Faster action on potholes and waterlogged patches that can throw a two-wheeler off balance.
- **For pedestrians:** Faded or damaged crossings, especially near schools, move up the repair queue.
- **For road agencies:** One map of open, repaired, and re-verified hazards with image evidence.

---

## 5. Technical Architecture

| On the Bus | Server | Users |
| :--- | :--- | :--- |
| Camera + GPS | FastAPI ingestion | React + MapLibre map |
| YOLOv8 on RK3588 | Location clustering | Priority list |
| Face and plate blur | SQLite or PostgreSQL + PostGIS | Work orders |
| Local buffer for weak network | Re-verification logic | Evidence with SHA-256 checksum |

- **Works with poor connectivity:** Alerts are stored on the bus and sent when the network returns.
- **Privacy by design:** Blur before sharing, to support DPDP Act 2023 obligations.

---

## 6. Model Results & Known Failure Modes

| Model | Precision | Recall | mAP@50 |
| :--- | :---: | :---: | :---: |
| Pothole detector *(team-reported, 26,000+ images)* | 94% | — | — |
| Zebra crossing detector | 98% | 99% | 99% |

- Alerts are confirmed by repeat sightings or a human reviewer before action.
- **Where it fails:** Shadows, puddles, tar patches, manholes, and blocked views. Repeat passes give more chances to confirm or reject a hazard.

---

## 7. Road Safety Impact & Pilot Targets

| Measure | How Measured | Pilot Target (Proposed) |
| :--- | :--- | :--- |
| Time to verified repair | First detection to clean re-pass | 30% lower than baseline |
| Repairs that hold | Claimed repairs passing re-check | At least 80% |
| Alert quality | Alerts confirmed by human review | At least 80% |
| Crossing coverage | Route school crossings checked weekly | At least 90% |
| Harm at treated spots | Crashes and injuries, before vs. after | Track; needs 12+ months |

> Month 1 records the baseline from the current complaint process and hand-labels a sample of route footage. Targets are goals to test, not results achieved.

---

## 8. Feasibility, Cost & Adoption

| Per-Bus Component (Estimate) | Cost (₹) |
| :--- | :---: |
| RK3588 compute board | 18,000–28,000 |
| Cameras | 5,000–9,000 |
| GPS and 4G | 5,000–8,000 |
| Storage, enclosure, power | 7,000–10,000 |
| **Total per bus** | **35,000–55,000** |

*Estimates exclude installation, data, server, and staff time.*

- **Pilot:** 1 city, 10 buses, 3 months (~₹3.5–5.5 lakh hardware).
- **Adoption path:** Start with one depot and one ward; share a weekly verified-hazard list with the road team.
- **Risks & Mitigations:**
  - *False alerts:* Human review and repeat sightings before a work order.
  - *Blocked view:* Later trips give another look at the same spot.
  - *No follow-up:* Name an owner and repair deadline for each road before the pilot.

---

## 9. Scalability & Core Skills

- **Stage 1:** 10 buses, one city
- **Stage 2:** More depots and wards
- **Stage 3:** Other cities
- **Stage 4:** Inter-city and rural bus routes
- *Limit:* Roads without bus routes need other vehicles or citizen reports.

Core domains: **Computer vision** (YOLOv8), **Edge systems** (RK3588 & GPS), **Backend & GIS** (FastAPI, PostGIS, clustering), **Dashboard** (React & MapLibre).

---

## 10. Roadmap & Support Needed

| When | Work | Exit Check |
| :--- | :--- | :--- |
| Month 1 | Baseline, route footage, night and monsoon labels | Published test set and failures |
| Month 2 | Retrain; install on 10 buses | Alert quality reviewed |
| Months 3–4 | Live pilot with road team | Time to verified repair |
| Month 5+ | District rollout if targets hold | Agency sign-off |

**Support needed:** Bus access from a transport operator · A road agency to act on alerts · Locally labelled road data · Mentoring on pilot design.
