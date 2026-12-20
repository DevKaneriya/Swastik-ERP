from calendar import monthrange
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from apps.common.commands import locked, require
from apps.finance.services import journal, money

from .models import Attendance, Employee, Holiday, Leave, Payslip

LOCAL = ZoneInfo("Asia/Kolkata")


def day_start(day: date) -> datetime:
    return datetime.combine(day, time.min, tzinfo=LOCAL)


def leave_window(leave):
    start = day_start(leave.start)
    if not leave.half_day:
        return start, day_start(leave.end + timedelta(days=1))
    noon = start + timedelta(hours=12)
    return (noon, start + timedelta(days=1)) if leave.afternoon else (start, noon)


def unlocked(employee, start: date, end: date) -> None:
    require(
        not Payslip.objects.filter(
            employee=employee, month__range=(start.replace(day=1), end.replace(day=1))
        ).exists(),
        "Payroll already prepared for this period.",
    )


def attendance(
    employee, start: datetime, end: datetime, break_minutes=0, shift=None, reason=""
):
    require(end > start, "Clock-out must follow clock-in.")
    require(
        break_minutes * 60 < (end - start).total_seconds(),
        "Break must be shorter than shift.",
    )
    first = start.astimezone(LOCAL).date()
    last = (end - timedelta(microseconds=1)).astimezone(LOCAL).date()
    unlocked(employee, first, last)
    require(
        not Attendance.objects.filter(employee=employee, start__lt=end, end__gt=start)
        .exclude(pk=shift.pk if shift else None)
        .exists(),
        "Shift overlaps another shift.",
    )
    for leave in Leave.objects.filter(
        employee=employee, status="approved", start__lte=last, end__gte=first
    ):
        left, right = leave_window(leave)
        require(end <= left or start >= right, "Shift overlaps approved leave.")
    if shift:
        unlocked(
            employee,
            shift.start.astimezone(LOCAL).date(),
            (shift.end - timedelta(microseconds=1)).astimezone(LOCAL).date(),
        )
        if not shift.original_start:
            shift.original_start, shift.original_end, shift.original_break = (
                shift.start,
                shift.end,
                shift.break_minutes,
            )
        shift.correction += (
            f"{shift.start} - {shift.end}, break {shift.break_minutes}: {reason}; "
        )
        shift.start, shift.end, shift.break_minutes = start, end, break_minutes
        shift.save()
        return shift
    return Attendance.objects.create(
        company_id=employee.company_id,
        employee=employee,
        start=start,
        end=end,
        break_minutes=break_minutes,
    )


def leave_units(company, start, end, half_day):
    holidays = Holiday.objects.filter(
        company_id=company, date__range=(start, end)
    ).count()
    days = (end - start).days + 1 - holidays
    return Decimal(days) / 2 if half_day else Decimal(days)


def worked(shift, start, end):
    # Cumulative rounding preserves the total across month boundaries.
    seconds = (shift.end - shift.start).total_seconds()
    minutes = int(seconds // 60) - shift.break_minutes

    def elapsed(moment):
        return int(minutes * (moment - shift.start).total_seconds() / seconds)

    return elapsed(min(end, shift.end)) - elapsed(max(start, shift.start))


def request_leave(
    employee, start: date, end: date, paid: bool, half_day=False, afternoon=False
):
    require(
        start <= end and start.year == end.year and end < date.max,
        "Use a valid range within one calendar year.",
    )
    from apps.organizations.models import Company

    Company.objects.select_for_update().get(pk=employee.company_id)
    require(not half_day or start == end, "Half-day leave must use a single date.")
    require(
        leave_units(employee.company_id, start, end, half_day) > 0,
        "All selected dates are holidays.",
    )
    unlocked(employee, start, end)
    overlap = Leave.objects.filter(
        employee=employee,
        status__in=("pending", "approved"),
        start__lte=end,
        end__gte=start,
    )
    if half_day:
        overlap = overlap.exclude(half_day=True, afternoon=not afternoon)
    require(not overlap.exists(), "Overlapping leave.")
    return Leave.objects.create(
        company_id=employee.company_id,
        employee=employee,
        start=start,
        end=end,
        paid=paid,
        half_day=half_day,
        afternoon=half_day and afternoon,
    )


def review_leave(company: int, pk: int, actor, action: str):
    leave = locked(Leave, company, pk)
    employee = locked(Employee, company, leave.employee_id)
    require(employee.user_id != actor.pk, "Cannot review your own leave.")
    unlocked(employee, leave.start, leave.end)
    if action == "cancel":
        require(leave.status == "approved", "Only approved leave can be cancelled.")
        leave.status = "cancelled"
    else:
        require(leave.status == "pending", "Leave already reviewed.")
        leave.status = "rejected"
        if action == "approve":
            left, right = leave_window(leave)
            require(
                not Attendance.objects.filter(
                    employee=employee,
                    start__lt=right,
                    end__gt=left,
                ).exists(),
                "Leave overlaps attendance.",
            )
            if leave.paid:
                used = sum(
                    leave_units(company, row.start, row.end, row.half_day)
                    for row in Leave.objects.filter(
                        employee=employee,
                        status="approved",
                        paid=True,
                        start__year=leave.start.year,
                    )
                )
                require(
                    used + leave_units(company, leave.start, leave.end, leave.half_day)
                    <= employee.leave_days,
                    "Insufficient leave entitlement.",
                )
            leave.status = "approved"
    leave.reviewer = actor
    leave.save()
    return leave


def prepare(
    employee, actor, month: date, allowance=0, deduction=0, adjustment_reason=""
):
    require(
        not (allowance or deduction) or adjustment_reason,
        "Explain payroll adjustments.",
    )
    require(
        month.day == 1 and month.year < 9999, "Use the first day of a payroll month."
    )
    from apps.organizations.models import Company

    Company.objects.select_for_update().get(pk=employee.company_id)
    days = monthrange(month.year, month.month)[1]
    last = month + timedelta(days=days - 1)
    unlocked(employee, month, last)
    requests = Leave.objects.filter(employee=employee, start__lte=last, end__gte=month)
    require(
        not requests.filter(status="pending").exists(), "Review pending leave first."
    )
    paid = unpaid = 0
    for row in requests.filter(status="approved"):
        count = leave_units(
            employee.company_id, max(month, row.start), min(last, row.end), row.half_day
        )
        if row.paid:
            paid += count
        else:
            unpaid += count
    start = day_start(month)
    end = day_start(last + timedelta(days=1))
    shifts = Attendance.objects.filter(employee=employee, start__lt=end, end__gt=start)
    minutes = sum(worked(s, start, end) for s in shifts)
    # Synthetic monthly salary: paid leave is already included. Only unpaid days reduce it.
    net = (
        money(employee.monthly_salary * Decimal(days - unpaid) / days)
        + allowance
        - deduction
    )
    require(0 <= net < 10**12, "Net salary is outside payroll limits.")
    from apps.organizations.models import policy_for

    policy = policy_for(employee.company_id, month)
    rate = policy.withholding_rate if policy else 0
    withheld = money(net * rate / 100)
    return Payslip.objects.create(
        withholding=withheld,
        withholding_rate=rate,
        withholding_label=policy.withholding_label if policy else "",
        company_id=employee.company_id,
        employee=employee,
        month=month,
        prepared_by=actor,
        gross=employee.monthly_salary,
        allowance=allowance,
        deduction=deduction,
        adjustment_reason=adjustment_reason,
        payable_days=days - unpaid,
        paid_leave=paid,
        unpaid_leave=unpaid,
        worked_minutes=int(minutes),
        net=net - withheld,
    )


def settle(company: int, pk: int, actor, action: str):
    slip = locked(Payslip, company, pk)
    require(actor.pk != slip.employee.user_id, "Cannot approve or pay your own salary.")
    if action == "finalize":
        require(slip.status == "draft", "Already finalized.")
        slip.status = "finalized"
        if slip.withholding:
            journal(
                company,
                actor,
                f"Payroll {pk} withholding",
                "Payroll expense",
                "Payroll withholding payable",
                slip.withholding,
            )
        journal(
            company,
            actor,
            f"Payroll {pk}",
            "Payroll expense",
            "Salary payable",
            slip.net,
        )
    else:
        require(slip.status == "finalized", "Only finalized salaries may be paid.")
        slip.status = "paid"
        journal(
            company, actor, f"Payroll {pk} paid", "Salary payable", "Bank", slip.net
        )
    slip.save()
    return slip
