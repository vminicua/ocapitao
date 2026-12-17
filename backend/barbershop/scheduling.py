"""Regras da agenda: horário da casa, folgas, conflitos e horários livres."""
from datetime import date, datetime, time, timedelta

from django.db.models import Q
from django.utils import timezone

from accounts.models import Employee
from settings_app.models import Settings

from .models import Appointment, ScheduleBlock

ACTIVE_STATUSES = [Appointment.Status.SCHEDULED, Appointment.Status.CONFIRMED, Appointment.Status.IN_PROGRESS]


def local_datetime(day: date, moment: time) -> datetime:
    return timezone.make_aware(datetime.combine(day, moment))


def current_settings() -> Settings:
    return Settings.objects.filter(deleted_at__isnull=True).order_by("created_at").first() or Settings()


def opening_window(day: date, config: Settings | None = None) -> tuple[datetime, datetime] | None:
    config = config or current_settings()
    if day.weekday() in (config.closed_weekdays or []):
        return None
    start, end = local_datetime(day, config.opening_time), local_datetime(day, config.closing_time)
    if end <= start:
        # Fecho à meia-noite ou depois.
        end += timedelta(days=1)
    return start, end


def block_occurrences(block: ScheduleBlock, start: datetime, end: datetime) -> list[tuple[datetime, datetime]]:
    """Períodos do bloqueio que tocam no intervalo pedido."""
    if not block.repeats_weekly:
        return [(block.starts_at, block.ends_at)] if block.starts_at < end and block.ends_at > start else []
    length = block.ends_at - block.starts_at
    weeks = max(0, (start - length - block.starts_at).days // 7)
    occurrence = block.starts_at + timedelta(weeks=weeks)
    result = []
    while occurrence < end:
        if block.repeat_until and timezone.localtime(occurrence).date() > block.repeat_until:
            break
        if occurrence + length > start:
            result.append((occurrence, occurrence + length))
        occurrence += timedelta(weeks=1)
    return result


def blocks_between(employee_ids, start: datetime, end: datetime):
    blocks = ScheduleBlock.objects.filter(deleted_at__isnull=True, starts_at__lt=end).filter(
        Q(employee__isnull=True) | Q(employee_id__in=employee_ids)
    ).filter(Q(repeats_weekly=True) | Q(ends_at__gt=start))
    return [(block, period) for block in blocks for period in block_occurrences(block, start, end)]


def appointments_between(employee_ids, start: datetime, end: datetime, exclude_id=None):
    candidates = Appointment.objects.filter(
        employee_id__in=employee_ids, status__in=ACTIVE_STATUSES, deleted_at__isnull=True,
        scheduled_for__lt=end, scheduled_for__gt=start - timedelta(days=1),
    ).select_related("service", "customer")
    if exclude_id:
        candidates = candidates.exclude(pk=exclude_id)
    return [item for item in candidates if item.ends_at > start]


def slot_problem(employee, start: datetime, end: datetime, *, exclude_id=None, outside_hours=False) -> str | None:
    """Motivo pelo qual o horário não pode ser marcado, ou None se estiver livre."""
    if not outside_hours:
        window = opening_window(timezone.localtime(start).date())
        if window is None:
            return "A casa está fechada neste dia."
        if start < window[0] or end > window[1]:
            opening, closing = (timezone.localtime(value).strftime("%H:%M") for value in window)
            return f"O serviço tem de caber no horário de funcionamento ({opening} às {closing})."
    blocked = blocks_between([employee.pk], start, end)
    if blocked:
        reason = blocked[0][0].reason
        return f"Horário bloqueado{f': {reason}' if reason else ''}."
    conflicts = appointments_between([employee.pk], start, end, exclude_id)
    if conflicts:
        begin, finish = (timezone.localtime(value).strftime("%H:%M") for value in (conflicts[0].scheduled_for, conflicts[0].ends_at))
        return f"O colaborador já possui uma marcação neste horário ({begin} às {finish})."
    return None


def bookable_employees(department: str):
    """Quem recebe marcações. O caixa pode estar no departamento, mas não atende."""
    employees = Employee.objects.filter(
        is_active_employee=True, deleted_at__isnull=True, user__is_active=True
    ).exclude(user__role__code="cashier").select_related("user")
    team = employees.filter(department=department)
    return list(team if team.exists() else employees.filter(department=Employee.Department.MANAGEMENT))


def free_slots(day: date, employees, duration: int, exclude_id=None) -> list[dict]:
    config = current_settings()
    window = opening_window(day, config)
    if window is None or not employees or duration <= 0:
        return []
    opening, closing = window
    ids = [employee.pk for employee in employees]
    busy = {pk: [] for pk in ids}
    for item in appointments_between(ids, opening, closing, exclude_id):
        busy[item.employee_id].append((item.scheduled_for, item.ends_at))
    for block, period in blocks_between(ids, opening, closing):
        for pk in [block.employee_id] if block.employee_id else ids:
            busy[pk].append(period)
    step, length, now = timedelta(minutes=max(5, config.appointment_slot_minutes)), timedelta(minutes=duration), timezone.now()
    slots, start = [], opening
    while start + length <= closing:
        if start >= now:
            free = [pk for pk in ids if all(end <= start or begin >= start + length for begin, end in busy[pk])]
            if free:
                slots.append({"start": start.isoformat(), "employee_ids": [str(pk) for pk in free]})
        start += step
    return slots
