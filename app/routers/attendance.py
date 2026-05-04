import io
from datetime import date, timedelta, datetime
from fastapi import APIRouter, Request, Query
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select, func, and_
from openpyxl import Workbook
from fpdf import FPDF

from app.database import async_session
from app.models.attendance import Attendance
from app.models.person import Person

router = APIRouter(prefix="/attendance", tags=["attendance"])
templates = Jinja2Templates(directory="app/templates")


@router.get("/", response_class=HTMLResponse)
async def attendance_page(
    request: Request,
    view: str = Query("daily", pattern="^(daily|weekly|monthly)$"),
    date_str: str = Query(None),
):
    today = date.today()

    if view == "daily":
        target_date = date.fromisoformat(date_str) if date_str else today
        start = target_date
        end = target_date
        period_label = target_date.strftime("%B %d, %Y")
        prev_date = (target_date - timedelta(days=1)).isoformat()
        next_date = (target_date + timedelta(days=1)).isoformat()
    elif view == "weekly":
        ref = date.fromisoformat(date_str) if date_str else today
        start = ref - timedelta(days=ref.weekday())  # Monday
        end = start + timedelta(days=6)  # Sunday
        period_label = f"{start.strftime('%b %d')} - {end.strftime('%b %d, %Y')}"
        prev_date = (start - timedelta(days=7)).isoformat()
        next_date = (start + timedelta(days=7)).isoformat()
    else:  # monthly
        ref = date.fromisoformat(date_str) if date_str else today
        start = ref.replace(day=1)
        next_month = (start + timedelta(days=32)).replace(day=1)
        end = next_month - timedelta(days=1)
        period_label = start.strftime("%B %Y")
        prev_date = (start - timedelta(days=1)).replace(day=1).isoformat()
        next_date = next_month.isoformat()

    async with async_session() as session:
        # Get attendance records with person names
        stmt = (
            select(Attendance, Person.name)
            .join(Person, Attendance.person_id == Person.id)
            .where(and_(Attendance.date >= start, Attendance.date <= end))
            .order_by(Attendance.date.desc(), Attendance.first_seen.desc())
        )
        result = await session.execute(stmt)
        rows = result.all()

        records = []
        for att, pname in rows:
            records.append({
                "id": att.id,
                "person_name": pname,
                "date": att.date.strftime("%Y-%m-%d"),
                "first_seen": att.first_seen.strftime("%H:%M:%S") if att.first_seen else "-",
                "last_seen": att.last_seen.strftime("%H:%M:%S") if att.last_seen else "-",
                "status": att.status or "on_time",
            })

        # Stats
        total_records = len(records)
        on_time = sum(1 for r in records if r["status"] == "on_time")
        late = sum(1 for r in records if r["status"] == "late")
        unique_people = len(set(r["person_name"] for r in records))

        # Streaks — per person, consecutive days with attendance
        streaks = await _compute_streaks(session)

    return templates.TemplateResponse(request, "attendance.html", {
        "view": view,
        "records": records,
        "period_label": period_label,
        "prev_date": prev_date,
        "next_date": next_date,
        "total_records": total_records,
        "on_time": on_time,
        "late": late,
        "unique_people": unique_people,
        "streaks": streaks,
    })


async def _compute_streaks(session) -> list:
    """Compute current attendance streak per person."""
    today = date.today()
    persons = await session.execute(select(Person))
    streaks = []
    for person in persons.scalars().all():
        streak = 0
        day = today
        while True:
            result = await session.execute(
                select(Attendance).where(
                    Attendance.person_id == person.id,
                    Attendance.date == day,
                )
            )
            if result.scalar_one_or_none():
                streak += 1
                day -= timedelta(days=1)
            else:
                break
        if streak > 0:
            streaks.append({"name": person.name, "streak": streak})
    streaks.sort(key=lambda x: x["streak"], reverse=True)
    return streaks[:10]


@router.get("/export/excel")
async def export_excel(
    start_date: str = Query(None),
    end_date: str = Query(None),
):
    today = date.today()
    start = date.fromisoformat(start_date) if start_date else today.replace(day=1)
    end = date.fromisoformat(end_date) if end_date else today

    async with async_session() as session:
        stmt = (
            select(Attendance, Person.name)
            .join(Person, Attendance.person_id == Person.id)
            .where(and_(Attendance.date >= start, Attendance.date <= end))
            .order_by(Attendance.date, Person.name)
        )
        result = await session.execute(stmt)
        rows = result.all()

    wb = Workbook()
    ws = wb.active
    ws.title = "Attendance"
    ws.append(["Date", "Name", "First Seen", "Last Seen", "Status"])
    for att, pname in rows:
        ws.append([
            att.date.strftime("%Y-%m-%d"),
            pname,
            att.first_seen.strftime("%H:%M:%S") if att.first_seen else "",
            att.last_seen.strftime("%H:%M:%S") if att.last_seen else "",
            att.status or "on_time",
        ])

    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    filename = f"attendance_{start}_{end}.xlsx"

    return StreamingResponse(
        buffer,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@router.get("/export/pdf")
async def export_pdf(
    start_date: str = Query(None),
    end_date: str = Query(None),
):
    today = date.today()
    start = date.fromisoformat(start_date) if start_date else today.replace(day=1)
    end = date.fromisoformat(end_date) if end_date else today

    async with async_session() as session:
        stmt = (
            select(Attendance, Person.name)
            .join(Person, Attendance.person_id == Person.id)
            .where(and_(Attendance.date >= start, Attendance.date <= end))
            .order_by(Attendance.date, Person.name)
        )
        result = await session.execute(stmt)
        rows = result.all()

    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 10, "Vision ID - Attendance Report", new_x="LMARGIN", new_y="NEXT", align="C")
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 8, f"Period: {start} to {end}", new_x="LMARGIN", new_y="NEXT", align="C")
    pdf.ln(5)

    # Table header
    pdf.set_font("Helvetica", "B", 10)
    col_widths = [30, 50, 30, 30, 25]
    headers = ["Date", "Name", "First Seen", "Last Seen", "Status"]
    for w, h in zip(col_widths, headers):
        pdf.cell(w, 8, h, border=1, align="C")
    pdf.ln()

    # Table rows
    pdf.set_font("Helvetica", "", 9)
    for att, pname in rows:
        pdf.cell(col_widths[0], 7, att.date.strftime("%Y-%m-%d"), border=1)
        pdf.cell(col_widths[1], 7, pname[:20], border=1)
        pdf.cell(col_widths[2], 7, att.first_seen.strftime("%H:%M") if att.first_seen else "", border=1, align="C")
        pdf.cell(col_widths[3], 7, att.last_seen.strftime("%H:%M") if att.last_seen else "", border=1, align="C")
        pdf.cell(col_widths[4], 7, att.status or "on_time", border=1, align="C")
        pdf.ln()

    buffer = io.BytesIO()
    pdf.output(buffer)
    buffer.seek(0)
    filename = f"attendance_{start}_{end}.pdf"

    return StreamingResponse(
        buffer,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )
