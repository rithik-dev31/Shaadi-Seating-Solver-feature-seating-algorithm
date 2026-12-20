<div align="center">

# 💍 Shaadi Seating Solver

**400 guests. 40 tables. Two feuding uncles. One button.**

A wedding seating planner that keeps grandparents out of the draught, leaves room for wheelchairs, and re-seats last-minute RSVPs with *the fewest possible moves*.

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Django](https://img.shields.io/badge/Django-4.2%2B-092E20?logo=django&logoColor=white)
![Three.js](https://img.shields.io/badge/Three.js-3D%20view-000000?logo=three.js&logoColor=white)
![Tests](https://img.shields.io/badge/tests-16%20passing-brightgreen)
![AWS Ready](https://img.shields.io/badge/AWS-Lambda%20%7C%20Step%20Functions%20%7C%20Amplify-FF9900?logo=amazonaws&logoColor=white)
![License](https://img.shields.io/badge/license-MIT-blue)

*Built for the AWS Winter Internship challenge*

</div>

---

## 🧠 The problem (caveman version)
Big wedding. Many families. Many tables. Humans do the seating by hand, so aunties fight, Grandma ends up in the cold wind, and the wheelchair can't get through. Everyone wants the same warm tables, and then a family RSVPs at the last minute.

**Our fix:** a website that does the seating, and re-does it smartly when plans change.

## ✨ Features
| | |
|---|---|
| 📝 **Booking page** | Families RSVP with age groups, grandparents, wheelchair users, zone preferences and whole-family "keep away" choices. |
| ✅ **Table decisions** | Guests can accept a proposed table or request another fitting option. Accepted families are pinned by the solver. |
| 🗺️ **Admin dashboard** | Live seating map, stats, warnings, table setup, guest rules, search and a waiting list. |
| ▶️ **One-click solver** | Greedy placement + local-search optimisation. 400 guests in under a second. |
| ⏰ **Late-RSVP mode** | Seats newcomers while existing guests stay put. It moves only the fewest guests needed, then falls back to a full reshuffle only if more people can be seated. |
| 🖱️ **Drag & drop + 🔒 lock** | Move guests by hand and pin them so the solver never touches them. |
| 🌡️ **Layout-aware zones** | Cool, neutral and warm zones are calculated from the hall layout, rather than typed in manually. |
| 🎥 **3D venue view** | Three.js drone, top and free-look modes show live assignments, table details and a walking route for a family. |
| 🧪 **Tested solver** | 16 unit tests cover hard rules, soft preferences, locking and late-RSVP repairs. |

## 🧩 How the solver thinks
**Hard rules (never broken)**
- A table never overflows.
- "Keep apart" pairs never share a table.
- Wheelchair guests go only to accessible tables, and each counts as **2 seats**.
- A family-level "keep away" choice becomes a separate rule for every guest pair.

**Soft rules (scored)**
- Families sit together (+2 per pair).
- Grandparents avoid cool/draughty tables (−10).
- Warm tables go to elders first, then early RSVPs.
- "Sit together" requests are honoured (+5).
- Families can prefer a warm, neutral or cool table.

**Algorithm**
1. **Greedy:** order parties by elders → early RSVP, then put each guest on the best-scoring valid table.
2. **Local search:** swap random pairs of guests and keep a swap only if the total score improves and every hard rule still holds.
3. **Late RSVP:** keep existing assignments, place only the new guests, and use a small repair that moves one or two existing guests if a newcomer is stuck.
4. **Full fallback:** only if the repair cannot fit everyone, try a full reshuffle while preserving accepted/manual pins.

## 🏗️ Architecture
```mermaid
flowchart LR
  B[Booking page] -->|POST /api/rsvp| API
  A[Admin page] -->|solve / swap / tables| API
  V[3D view] -->|GET /api/assignments| API
  API[Django JSON API] -->|plain dicts| S[solver/engine.py<br/>pure Python]
  API --> DB[(SQLite)]
  H[solver/hall.py<br/>layout zones] --> API
```
```
Shaadi-Seating-Solver/
├── config/        # settings, urls
├── core/          # models, JSON API views, seed and audit commands
├── solver/        # pure Python solver, hall layout logic and tests
└── templates/     # booking.html, admin.html, view3d.html
```

## 🚀 Quick start
```bash
git clone https://github.com/Yazhne/Shaadi-Seating-Solver.git
cd Shaadi-Seating-Solver
pip install -r requirements.txt
python manage.py migrate
python manage.py seed          # 40 tables, ~400 guests, two feuding uncles
python manage.py runserver
```
| Page | URL |
|---|---|
| Booking | http://127.0.0.1:8000/ |
| Admin | http://127.0.0.1:8000/admin-panel/ |
| 3D view | http://127.0.0.1:8000/3d/ |

**60-second demo:** open Admin → **Generate seating** → submit a late wheelchair family on the booking page → **Seat new RSVPs** → watch the move count and the new orange dots in 3D.

## 🔌 API
| Method | Endpoint | What it does |
|---|---|---|
| POST | `/api/rsvp/` | Submit a family RSVP; the server seats it immediately |
| GET | `/api/families/` | List families for whole-family keep-away choices |
| GET | `/api/party/<id>/` | Table assignment for a family |
| POST | `/api/party/<id>/accept/` | Accept the proposed table and lock the family |
| POST | `/api/party/<id>/next/` | Decline the current table and try the next fitting option |
| GET / POST | `/api/tables/` | List or add tables |
| GET / POST | `/api/constraints/` | List or add separate/together rules |
| GET | `/api/assignments/` | Full seating state, stats, unseated guests |
| POST | `/api/solve/` | `{"mode": "full"}` or `{"mode": "late"}` |
| POST | `/api/assignments/swap/` | Move or lock one guest |

## 🧪 Tests
```bash
python -m unittest solver.tests -v
```

Run the end-to-end seating audit against a freshly seeded 400-guest hall:

```bash
python manage.py audit_seating
```

## ☁️ AWS architecture
```mermaid
flowchart LR
  U[Browser] --> AMP[AWS Amplify<br/>booking / admin / 3D pages]
  AMP -->|fetch /api/*| DJ[Django + SQLite<br/>source of truth]
  DJ -->|StartSyncExecution| SF[Step Functions Express]
  SF --> V[Lambda: validate] --> S[Lambda: solve<br/>solver/engine.py] --> C{score check}
  C --> N[SNS notify]
  SF -->|plan| DJ
```
- **Amplify** hosts the static pages (`amplify.yml`, `scripts/build_frontend.py`).
- **Lambda + Step Functions** run *validate → solve → score check → notify* (`aws/`).
- **Django keeps SQLite**: it sends guests/tables/rules to the workflow and saves the returned plan.
  Without `SOLVER_STATE_MACHINE_ARN` everything runs locally exactly as before.

Full setup: [docs/AWS_DEPLOYMENT.md](docs/AWS_DEPLOYMENT.md). AWS tests: `python -m unittest aws.tests.test_aws -v`.

## 👥 Team
| Role | Who |
|---|---|
| Web and solver | Sweta, `<teammate>` |
| Cloud and hosting | `<teammate>`, `<teammate>` |

## 📄 License
MIT. See [LICENSE](LICENSE).
