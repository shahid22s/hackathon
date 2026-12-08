# Smart Personal Finance & Budget Management System

A production-grade, 5-layer Personal Finance & Budget Management application built with **Python 3.12**, **Streamlit**, **MySQL 8.0 (InnoDB)**, **PyJWT (`HS256`)**, and **bcrypt**.

---

## 🏗️ 5-Layer Architecture

```text
┌──────────────────────────────────────────────────────────────────────┐
│ Layer 1: Presentation UI (app.py — Multi-Page Streamlit App)         │
│   Passes st.session_state["jwt_token"] on every protected operation  │
├──────────────────────────────────────────────────────────────────────┤
│ Layer 2: Auth & Ownership Guard (src/auth/jwt_handler.py,            │
│   authorization.py — bcrypt salted hashes + PyJWT HS256 + NFR-08)    │
├──────────────────────────────────────────────────────────────────────┤
│ Layer 3: Business Logic Services (src/services/* — Validation,       │
│   Transactions, Budget Alerts, Recurring Engine, Analytics, Exports) │
├──────────────────────────────────────────────────────────────────────┤
│ Layer 4: Data Access Repositories (src/repositories/* — Strictly     │
│   parameterized %s SQL queries filtered by user_id = %s)             │
├──────────────────────────────────────────────────────────────────────┤
│ Layer 5: Relational Persistence (src/db/database.py — MySQL 8.0      │
│   InnoDB utf8mb4 tables with Foreign Keys & Composite Unique Keys)   │
└──────────────────────────────────────────────────────────────────────┘
```

---

## ✨ Key Capabilities (`FR-01` – `FR-11`)

- **Authentication & Multi-User Isolation (`FR-01`, `FR-02`, `NFR-02`, `NFR-03`, `NFR-08`)**: Salted `bcrypt` password hashing, signed `HS256` JWT issuance/verification, and strict per-user SQL ownership scoping.
- **Transaction Management (`FR-03`, `FR-04`, `NFR-05`)**: Full CRUD for income & expense entries with strict `amount > 0` validation (rejecting `0`, negative, `NaN`, `Inf`), category ownership checks, date-range filtering, and keyword search.
- **Budgets & Threshold Alerting (`FR-05`, `FR-07`)**: Monthly (`YYYY-MM`) and weekly (`YYYY-Www`) budgets (category-specific or overall), savings targets, and automatic status classification:
  - `OK` (`< 80%`)
  - `WARNING` (`80% .. 99.99%`)
  - `EXCEEDED` (`>= 100%` with exact PKR overrun calculation)
  - `UNALLOCATED` (`0.0%` safe handling when `allocated_amount == 0`)
- **Analytics & Visual Dashboards (`FR-06`, `FR-08`)**: Day, week, month, custom-range, and all-time financial summaries, category percentage breakdowns, and monthly/weekly trend charts.
- **Recurring Transactions Engine (`FR-09`)**: Weekly (`+7 days`) and monthly (`+1 calendar month` with end-of-month clamping) templates, upcoming schedule horizon projection, and idempotent due-transaction posting.
- **Authenticated Exports (`FR-11`)**: Download user-isolated `.csv` transaction ledgers and `.json` comprehensive financial summary reports.

---

## 🚀 Quickstart Guide (`NFR-06`)

### 1. Prerequisites
- **Python 3.12+**
- **MySQL 8.0+** running locally on `127.0.0.1:3306`

### 2. Clone & Install Dependencies
```powershell
git clone https://github.com/shahid22s/hackathon.git
cd hackathon
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 3. Configure Environment Variables
Copy `.env.example` to `.env` and set your local MySQL password:
```powershell
Copy-Item .env.example .env
```

```ini
DB_HOST=127.0.0.1
DB_PORT=3306
DB_USER=hackathon_user
DB_PASSWORD=your_mysql_password
DB_NAME=finance_demo
TEST_DB_NAME=finance_test
JWT_SECRET=local-dev-secret-key-2026
JWT_ALGORITHM=HS256
JWT_EXPIRY_MINUTES=120
```

### 4. Seed Fictional Demo Data (Idempotent)
```powershell
python -m src.seed.demo_seeder
```
Seeds two isolated demo personas in `finance_demo` (also available via one-click buttons on the login screen):
| Persona | Email | Password | Highlights |
| :--- | :--- | :--- | :--- |
| **Ayesha Khan** | `ayesha.demo@example.com` | `Demo@1234` | 5 months PKR history, `WARNING` (88%) & `EXCEEDED` (125%) budgets, 3 recurring rules |
| **Bilal Ahmed** | `bilal.demo@example.com` | `Demo@1234` | Agency founder ledger, monthly & weekly budgets, active recurring templates |

### 5. Launch the Web Application
```powershell
streamlit run app.py --server.port 8501
```
Open http://localhost:8501 in your browser.

---

## 🧪 Running Automated Tests

All tests execute exclusively against `TEST_DB_NAME=finance_test` (enforced via `tests/conftest.py`) and never modify `finance_demo`:

```powershell
pytest -v
```

---

## 📦 Build Pitch Deck & Submission Package

```powershell
python scripts/build_submission.py
```
Generates:
- `presentation/Smart_Personal_Finance_Pitch.pptx` (6-slide executive architecture & demo pitch deck)
- `submission/Smart_Personal_Finance_Hackathon.zip` (clean submission archive excluding `.venv`, `.git`, `__pycache__`, `.env`)

See [`docs/TRACEABILITY.md`](docs/TRACEABILITY.md) for the complete `FR-01`..`FR-11` and `NFR-01`..`NFR-08` requirement-to-test matrix.
