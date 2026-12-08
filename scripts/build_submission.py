"""Generate 6-slide hackathon pitch deck (.pptx) and clean submission archive (.zip)."""

from __future__ import annotations

import zipfile
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PRESENTATION_DIR = PROJECT_ROOT / "presentation"
SUBMISSION_DIR = PROJECT_ROOT / "submission"
PPTX_PATH = PRESENTATION_DIR / "Smart_Personal_Finance_Pitch.pptx"
ZIP_PATH = SUBMISSION_DIR / "Smart_Personal_Finance_Hackathon.zip"

NAVY = RGBColor(15, 23, 42)
ACCENT_BLUE = RGBColor(37, 99, 235)
TEAL = RGBColor(13, 148, 136)
LIGHT_BG = RGBColor(248, 250, 252)
WHITE = RGBColor(255, 255, 255)
DARK_TEXT = RGBColor(30, 41, 59)
MUTED_TEXT = RGBColor(100, 116, 139)

EXCLUDED_DIRS = {
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "submission",
    ".idea",
    ".vscode",
}
EXCLUDED_FILES = {".env", ".DS_Store", "Thumbs.db"}


def _style_header(slide, title_text: str, subtitle_text: str) -> None:
    banner = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.333), Inches(1.35)
    )
    banner.fill.solid()
    banner.fill.fore_color.rgb = NAVY
    banner.line.fill.background()

    accent = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(0), Inches(1.35), Inches(13.333), Inches(0.08)
    )
    accent.fill.solid()
    accent.fill.fore_color.rgb = TEAL
    accent.line.fill.background()

    tx_box = slide.shapes.add_textbox(Inches(0.6), Inches(0.18), Inches(12.1), Inches(1.05))
    tf = tx_box.text_frame
    tf.word_wrap = True

    p = tf.paragraphs[0]
    p.text = title_text
    p.font.size = Pt(26)
    p.font.bold = True
    p.font.color.rgb = WHITE

    p2 = tf.add_paragraph()
    p2.text = subtitle_text
    p2.font.size = Pt(13)
    p2.font.color.rgb = RGBColor(148, 163, 184)


def _add_card(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    heading: str,
    bullets: list[str],
    accent_color: RGBColor = ACCENT_BLUE,
) -> None:
    card = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE,
        Inches(left),
        Inches(top),
        Inches(width),
        Inches(height),
    )
    card.fill.solid()
    card.fill.fore_color.rgb = LIGHT_BG
    card.line.color.rgb = RGBColor(203, 213, 225)
    card.line.width = Pt(1)

    bar = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE,
        Inches(left),
        Inches(top),
        Inches(width),
        Inches(0.1),
    )
    bar.fill.solid()
    bar.fill.fore_color.rgb = accent_color
    bar.line.fill.background()

    tb = slide.shapes.add_textbox(
        Inches(left + 0.22),
        Inches(top + 0.2),
        Inches(width - 0.44),
        Inches(height - 0.35),
    )
    tf = tb.text_frame
    tf.word_wrap = True

    h = tf.paragraphs[0]
    h.text = heading
    h.font.size = Pt(17)
    h.font.bold = True
    h.font.color.rgb = NAVY
    h.space_after = Pt(8)

    for item in bullets:
        bp = tf.add_paragraph()
        bp.text = f"• {item}"
        bp.font.size = Pt(13.5)
        bp.font.color.rgb = DARK_TEXT
        bp.space_after = Pt(5)


def build_pitch_deck() -> Path:
    """Create the 6-slide executive PowerPoint presentation."""
    PRESENTATION_DIR.mkdir(parents=True, exist_ok=True)
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank_layout = prs.slide_layouts[6]

    # Slide 1: Title & Team
    s1 = prs.slides.add_slide(blank_layout)
    bg = s1.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.333), Inches(7.5))
    bg.fill.solid()
    bg.fill.fore_color.rgb = NAVY
    bg.line.fill.background()

    stripe = s1.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.8), Inches(2.1), Inches(0.14), Inches(3.2))
    stripe.fill.solid()
    stripe.fill.fore_color.rgb = TEAL
    stripe.line.fill.background()

    tbox = s1.shapes.add_textbox(Inches(1.2), Inches(2.0), Inches(11.2), Inches(3.8))
    tf = tbox.text_frame
    tf.word_wrap = True
    p0 = tf.paragraphs[0]
    p0.text = "SMART PERSONAL FINANCE &\nBUDGET MANAGEMENT SYSTEM"
    p0.font.size = Pt(38)
    p0.font.bold = True
    p0.font.color.rgb = WHITE
    p0.space_after = Pt(14)

    p1 = tf.add_paragraph()
    p1.text = "5-Layer JWT-Secured Financial Workspace • MySQL 8.0 InnoDB • Streamlit Analytics"
    p1.font.size = Pt(18)
    p1.font.color.rgb = RGBColor(94, 234, 212)
    p1.space_after = Pt(24)

    p2 = tf.add_paragraph()
    p2.text = "Developer / Team: Shahid Hussain  |  Hackathon 2026 Submission"
    p2.font.size = Pt(15)
    p2.font.color.rgb = RGBColor(203, 213, 225)

    # Slide 2: Problem & Scope
    s2 = prs.slides.add_slide(blank_layout)
    _style_header(
        s2,
        "1. Problem Statement & Solution Scope",
        "Eliminating financial blind spots with proactive budget guardrails and strict multi-tenant security",
    )
    _add_card(
        s2,
        0.6,
        1.75,
        5.9,
        5.1,
        "Core Challenges Addressed",
        [
            "Fragmented income & expense tracking across spreadsheets with zero validation.",
            "Budget overruns discovered after month-end instead of real-time 80%/100% alerts.",
            "Forgotten recurring bills (rent, utilities, subscriptions) distorting net savings.",
            "Weak tenant boundaries or SQL injection risks in ad-hoc finance trackers.",
        ],
        accent_color=ACCENT_BLUE,
    )
    _add_card(
        s2,
        6.8,
        1.75,
        5.9,
        5.1,
        "Delivered Scope (FR-01 to FR-11)",
        [
            "JWT-authenticated multi-user accounts with salted bcrypt password storage.",
            "Full transaction CRUD with strict positive-amount (> 0) & category-ownership rules.",
            "Monthly & weekly budgets (category or overall) + savings target progress tracking.",
            "Recurring rule schedule projection & one-click due transaction materialization.",
            "Interactive KPI dashboard, trends, category breakdown & CSV/JSON exports.",
        ],
        accent_color=TEAL,
    )

    # Slide 3: 5-Layer Architecture & Security
    s3 = prs.slides.add_slide(blank_layout)
    _style_header(
        s3,
        "2. 5-Layer Architecture & Security Model",
        "Strict separation of concerns (NFR-01) and defense-in-depth multi-user isolation (NFR-08)",
    )
    _add_card(
        s3,
        0.6,
        1.75,
        6.1,
        5.1,
        "Clean 5-Layer Stack",
        [
            "Layer 1 — Presentation (app.py): Multi-page Streamlit UI passing session JWT.",
            "Layer 2 — Auth Guard (src/auth/): bcrypt hashing + PyJWT HS256 verification.",
            "Layer 3 — Business Services (src/services/): Pure math & domain rules.",
            "Layer 4 — Repositories (src/repositories/): 100% parameterized %s SQL queries.",
            "Layer 5 — Persistence (src/db/): MySQL 8.0 InnoDB with FKs & unique keys.",
        ],
        accent_color=ACCENT_BLUE,
    )
    _add_card(
        s3,
        7.0,
        1.75,
        5.7,
        5.1,
        "Zero-Trust Security Controls",
        [
            "NFR-02: Salted bcrypt (12 rounds); plaintext passwords never persisted.",
            "NFR-03: HS256 JWT validates user_id, email, iat, exp on every call.",
            "NFR-04: Parameterized pymysql DictCursor blocks SQL injection payloads.",
            "NFR-08: Every SELECT/UPDATE/DELETE filters explicitly by user_id = %s.",
            "Cross-user category attachment blocked with AuthorizationError.",
        ],
        accent_color=TEAL,
    )

    # Slide 4: Core Features & Demo Walkthrough
    s4 = prs.slides.add_slide(blank_layout)
    _style_header(
        s4,
        "3. Core Features & Live Judge Demo Walkthrough",
        "Pre-seeded fictional PKR personas ready for instant 1-click verification",
    )
    _add_card(
        s4,
        0.6,
        1.75,
        3.9,
        5.1,
        "1-Click Demo Personas",
        [
            "Ayesha Khan (Software Engineer): 5 months PKR history across 8 categories.",
            "Bilal Ahmed (Agency Founder): Isolated tenant ledger proving NFR-08.",
            "Idempotent seeder ensures repeatable demo state anytime.",
        ],
        accent_color=ACCENT_BLUE,
    )
    _add_card(
        s4,
        4.7,
        1.75,
        3.9,
        5.1,
        "Budget Alert Engine (FR-07)",
        [
            "OK (<80%): Utilities at 66.1% capacity.",
            "WARNING (80-99.99%): Groceries at 88.0%.",
            "EXCEEDED (>=100%): Dining at 125.0% with exact PKR overrun alert.",
            "UNALLOCATED: Safe 0.0% handling when allocated == 0.",
        ],
        accent_color=TEAL,
    )
    _add_card(
        s4,
        8.8,
        1.75,
        3.9,
        5.1,
        "Recurring & Exports",
        [
            "Horizon slider projects upcoming bills over 7–120 days.",
            "Auto-posts due items & advances weekly (+7d) / monthly (+1m) dates.",
            "1-click CSV ledger & JSON summary report downloads.",
        ],
        accent_color=ACCENT_BLUE,
    )

    # Slide 5: Testing, Traceability & CI
    s5 = prs.slides.add_slide(blank_layout)
    _style_header(
        s5,
        "4. Automated Testing, Traceability & CI Pipeline",
        "Deterministic verification on isolated finance_test database and GitHub Actions mysql:8.0",
    )
    _add_card(
        s5,
        0.6,
        1.75,
        6.0,
        5.1,
        "Pytest Suite (tests/)",
        [
            "conftest.py enforces APP_ENV=test -> finance_test exclusively (never finance_demo).",
            "test_auth_jwt.py: bcrypt salts, valid/missing/malformed/tampered/expired JWTs.",
            "test_transactions_budgets.py: CRUD, 0/neg/NaN rejection, 0%/80%/99.99%/100%/>100% budgets.",
            "test_recurring_analytics.py: Empty/deficit summaries, trends, Jan 31->Feb 28 recurring.",
            "test_integration_isolation.py: Cross-tenant isolation, SQLi safety & CSV/JSON exports.",
        ],
        accent_color=ACCENT_BLUE,
    )
    _add_card(
        s5,
        6.9,
        1.75,
        5.8,
        5.1,
        "CI & Traceability (NFR-06, NFR-07)",
        [
            "GitHub Actions (.github/workflows/ci.yml) spins up mysql:8.0 with health checks.",
            "Executes full pip install & pytest -v automatically on push and pull_request.",
            "Complete FR-01..FR-11 and NFR-01..NFR-08 matrix in docs/TRACEABILITY.md.",
            "Interactive Architecture & Traceability tab embedded directly in Streamlit UI.",
        ],
        accent_color=TEAL,
    )

    # Slide 6: Edge Cases & Future Roadmap
    s6 = prs.slides.add_slide(blank_layout)
    _style_header(
        s6,
        "5. Edge Cases Engineered & Future Roadmap",
        "Built for numerical accuracy today and extensible open-banking capabilities tomorrow",
    )
    _add_card(
        s6,
        0.6,
        1.75,
        6.0,
        5.1,
        "Boundary & Edge Cases Solved",
        [
            "Decimal(12,2) arithmetic eliminates floating-point rounding drift.",
            "Zero-allocation budgets & empty date ranges return 0.0% without ZeroDivisionError.",
            "NULL-safe overall budget upsert prevents duplicate MySQL NULL composite rows.",
            "Calendar-month clamping handles Jan 31 -> Feb 28/29 recurring transitions cleanly.",
            "Multi-cycle overdue catch-up posts each missed cycle & idempotently advances due date.",
        ],
        accent_color=ACCENT_BLUE,
    )
    _add_card(
        s6,
        6.9,
        1.75,
        5.8,
        5.1,
        "Next-Phase Product Roadmap",
        [
            "Multi-currency wallets with automated FX rate conversion into base PKR.",
            "PDF bank-statement parser & automated merchant categorization rules.",
            "Email / WhatsApp webhook notifications when budgets cross 80% WARNING.",
            "Shared household budgets with role-based viewer vs. contributor permissions.",
        ],
        accent_color=TEAL,
    )

    footer = s6.shapes.add_textbox(Inches(0.6), Inches(7.0), Inches(12.1), Inches(0.35))
    fp = footer.text_frame.paragraphs[0]
    fp.text = "github.com/shahid22s/hackathon  •  Thank You!"
    fp.alignment = PP_ALIGN.CENTER
    fp.font.size = Pt(12)
    fp.font.color.rgb = MUTED_TEXT

    prs.save(str(PPTX_PATH))
    return PPTX_PATH


def build_submission_zip() -> Path:
    """Bundle clean project source, tests, CI, docs, and pitch deck into submission zip."""
    SUBMISSION_DIR.mkdir(parents=True, exist_ok=True)
    if ZIP_PATH.exists():
        ZIP_PATH.unlink()

    with zipfile.ZipFile(ZIP_PATH, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(PROJECT_ROOT.rglob("*")):
            rel_parts = path.relative_to(PROJECT_ROOT).parts
            if any(part in EXCLUDED_DIRS for part in rel_parts):
                continue
            if path.is_dir():
                continue
            if path.name in EXCLUDED_FILES or path.suffix in {".pyc", ".pyo", ".log"}:
                continue
            zf.write(path, arcname=path.relative_to(PROJECT_ROOT).as_posix())

    return ZIP_PATH


if __name__ == "__main__":
    pptx_out = build_pitch_deck()
    zip_out = build_submission_zip()
    print(f"Generated presentation: {pptx_out}")
    print(f"Generated submission archive: {zip_out} ({zip_out.stat().st_size:,} bytes)")
