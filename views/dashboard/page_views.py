from datetime import date, timedelta
import json

from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import render, redirect
from django.db.models import Count, Q
from django.db.models.functions import TruncMonth, TruncDate
from django.contrib.auth.hashers import check_password

from models.user_models import UserModel
from utils.decorators import custom_login_required
from decorators.role_decorator import role_permission_required
from views.dashboard.workflow_job_views import ensure_default_workflow_types
from core.models import (
    SiteModel,
    EmployeeModel,
    EmployeeProfileModel,
    EmployerModel,
    EmployeeWorkflowModel,
    WorkflowTypeModel,
    ActivityLogModel,
)
from constants.message import UPDATE


# ========================
# Dashboard
# ========================
@custom_login_required("dashboard_login")
def dashboard(request):
    if not request.user.is_staff and EmployeeModel.objects.filter(
        user=request.user, is_deleted=False
    ).exists():
        return redirect("worker_profile")
    ensure_default_workflow_types()
    today = date.today()
    soon = today + timedelta(days=90)
    report_window = today + timedelta(days=14)

    employees = EmployeeModel.objects.filter(is_deleted=False)
    employers = EmployerModel.objects.filter(is_deleted=False)
    workflows = EmployeeWorkflowModel.objects.filter(is_deleted=False)
    users = UserModel.objects.filter(is_deleted=False)

    stats = {
        "employer_count": employers.count(),
        "employer_active": employers.filter(status="active").count(),
        "employee_count": employees.count(),
        "employee_active": employees.filter(status="active").count(),
        "employee_pending": employees.filter(status="registration_pending").count(),
        "employee_renewal": employees.filter(status="renewal_pending").count(),
        "employee_terminated": employees.filter(status="terminated").count(),
        "workflow_in_progress": workflows.filter(status="in_progress").count(),
        "workflow_finished": workflows.filter(status="finished").count(),
        "workflow_cancelled": workflows.filter(status="cancelled").count(),
        "user_count": users.filter(is_active=True).count(),
    }

    alerts = {
        "passport_expired": employees.filter(passport_expiry_date__lt=today).count(),
        "passport_expiring": employees.filter(
            passport_expiry_date__gte=today, passport_expiry_date__lte=soon
        ).count(),
        "visa_expired": employees.filter(visa_expiry_date__lt=today).count(),
        "visa_expiring": employees.filter(
            visa_expiry_date__gte=today, visa_expiry_date__lte=soon
        ).count(),
        "work_permit_expired": employees.filter(work_permit_expiry_date__lt=today).count(),
        "work_permit_expiring": employees.filter(
            work_permit_expiry_date__gte=today, work_permit_expiry_date__lte=soon
        ).count(),
        "report_90day_due": employees.filter(
            report_90day_date__gte=today, report_90day_date__lte=report_window
        ).count(),
        "report_90day_overdue": employees.filter(report_90day_date__lt=today).count(),
    }

    workflow_types = (
        WorkflowTypeModel.objects.filter(is_deleted=False)
        .annotate(
            in_progress=Count(
                "workflows",
                filter=Q(workflows__status="in_progress", workflows__is_deleted=False),
            ),
            finished=Count(
                "workflows",
                filter=Q(workflows__status="finished", workflows__is_deleted=False),
            ),
            cancelled=Count(
                "workflows",
                filter=Q(workflows__status="cancelled", workflows__is_deleted=False),
            ),
            total=Count("workflows", filter=Q(workflows__is_deleted=False)),
        )
        .order_by("order")
    )

    recent_employees = employees.select_related("employer").order_by("-created_at")[:8]
    recent_employers = employers.annotate(
        employee_count=Count("employees", filter=Q(employees__is_deleted=False))
    ).order_by("-created_at")[:8]

    attention_qs = employees.filter(
        Q(passport_expiry_date__isnull=False, passport_expiry_date__lte=soon)
        | Q(visa_expiry_date__isnull=False, visa_expiry_date__lte=soon)
        | Q(work_permit_expiry_date__isnull=False, work_permit_expiry_date__lte=soon)
        | Q(report_90day_date__isnull=False, report_90day_date__lte=report_window)
    ).select_related("employer")[:80]

    attention_rows = []
    for employee in attention_qs:
        items = []
        for label, expiry, window in (
            ("passport", employee.passport_expiry_date, 90),
            ("visa", employee.visa_expiry_date, 90),
            ("work_permit", employee.work_permit_expiry_date, 90),
            ("90day_report", employee.report_90day_date, 14),
        ):
            if not expiry:
                continue
            days = (expiry - today).days
            if days <= window:
                items.append({"label": label, "date": expiry, "days": days})
        if not items:
            continue
        soonest = min(items, key=lambda item: item["days"])
        attention_rows.append({"employee": employee, **soonest})
    attention_rows.sort(key=lambda row: row["days"])
    attention_rows = attention_rows[:8]

    six_months_ago = today.replace(day=1) - timedelta(days=160)
    monthly_raw = {}
    for row in (
        employees.filter(created_at__date__gte=six_months_ago)
        .annotate(month=TruncMonth("created_at"))
        .values("month")
        .annotate(c=Count("id"))
    ):
        month = row["month"]
        if month:
            monthly_raw[(month.year, month.month)] = row["c"]
    chart_labels = []
    chart_data = []
    month_cursor = date(today.year, today.month, 1)
    months = []
    for _ in range(6):
        months.append(month_cursor)
        year, month = (
            (month_cursor.year, month_cursor.month - 1)
            if month_cursor.month > 1
            else (month_cursor.year - 1, 12)
        )
        month_cursor = date(year, month, 1)
    for month_start in reversed(months):
        chart_labels.append(month_start.strftime("%b"))
        chart_data.append(monthly_raw.get((month_start.year, month_start.month), 0))

    # ---- Redesigned dashboard: extra aggregations ----
    last_12_start = (today.replace(day=1) - timedelta(days=335)).replace(day=1)
    last_14 = today - timedelta(days=14)
    next_7 = today + timedelta(days=7)
    in_30 = today + timedelta(days=30)
    this_month_start = today.replace(day=1)
    prev_month_end = this_month_start - timedelta(days=1)
    prev_month_start = prev_month_end.replace(day=1)

    hero = {
        "finished_12m": workflows.filter(status="finished", updated_at__date__gte=last_12_start).count(),
        "nationalities": EmployeeProfileModel.objects.filter(
            employee__is_deleted=False, nationality__isnull=False
        ).values("nationality_id").distinct().count(),
        "tabs_in_progress": sum(1 for wt in workflow_types if wt.in_progress),
        "actions_14d": ActivityLogModel.objects.filter(created_at__date__gte=last_14).count(),
    }

    kpi = {
        "workforce": stats["employee_count"],
        "workforce_new": employees.filter(created_at__date__gte=this_month_start).count(),
        "employers": stats["employer_count"],
        "employers_with_workers": employers.annotate(
            wc=Count("employees", filter=Q(employees__is_deleted=False))
        ).filter(wc__gt=0).count(),
        "wip": stats["workflow_in_progress"],
        "wip_tabs": sum(1 for wt in workflow_types if wt.in_progress),
        "finished_month": workflows.filter(status="finished", updated_at__date__gte=this_month_start).count(),
        "finished_last_month": workflows.filter(
            status="finished", updated_at__date__gte=prev_month_start, updated_at__date__lte=prev_month_end
        ).count(),
        "appointments_7d": workflows.filter(appointment_date__gte=today, appointment_date__lte=next_7).count(),
        "reports_due_15d": employees.filter(
            report_90day_date__gte=today, report_90day_date__lte=today + timedelta(days=15)
        ).count(),
        "docs_expiring_30d": (
            employees.filter(passport_expiry_date__gte=today, passport_expiry_date__lte=in_30).count()
            + employees.filter(visa_expiry_date__gte=today, visa_expiry_date__lte=in_30).count()
            + employees.filter(work_permit_expiry_date__gte=today, work_permit_expiry_date__lte=in_30).count()
        ),
    }

    # ---- 12-month buckets ----
    months_12 = []
    cursor = today.replace(day=1)
    for _ in range(12):
        months_12.append(cursor)
        cursor = (cursor - timedelta(days=1)).replace(day=1)
    months_12.reverse()
    month_labels = [m.strftime("%b %y") for m in months_12]

    def _monthly(qs, date_field):
        data = {}
        for row in qs.filter(**{f"{date_field}__date__gte": months_12[0]}).annotate(
            m=TruncMonth(date_field)
        ).values("m").annotate(c=Count("id")):
            if row["m"]:
                data[(row["m"].year, row["m"].month)] = row["c"]
        return [data.get((m.year, m.month), 0) for m in months_12]

    finished_by_month = _monthly(workflows.filter(status="finished"), "updated_at")
    new_by_month = _monthly(employees, "created_at")
    terminated_by_month = _monthly(employees.filter(status="terminated"), "updated_at")

    wip_pairs = [(wt.name, wt.in_progress) for wt in workflow_types if wt.in_progress]

    nat_rows = (
        EmployeeProfileModel.objects.filter(employee__is_deleted=False, nationality__isnull=False)
        .values("nationality__name").annotate(c=Count("id")).order_by("-c")[:6]
    )

    def _buckets(field):
        base = employees.filter(**{f"{field}__isnull": False})
        return [
            base.filter(**{f"{field}__lt": today}).count(),
            base.filter(**{f"{field}__gte": today, f"{field}__lt": today + timedelta(days=30)}).count(),
            base.filter(**{f"{field}__gte": today + timedelta(days=30), f"{field}__lt": today + timedelta(days=60)}).count(),
            base.filter(**{f"{field}__gte": today + timedelta(days=60), f"{field}__lte": today + timedelta(days=90)}).count(),
        ]

    visa_b = _buckets("visa_expiry_date")
    wp_b = _buckets("work_permit_expiry_date")
    pass_b = _buckets("passport_expiry_date")
    r90_b = _buckets("report_90day_date")
    doc_expiry = {
        "labels": ["Visa", "Work Permit", "Passport", "90-Day"],
        "expired": [visa_b[0], wp_b[0], pass_b[0], r90_b[0]],
        "d30": [visa_b[1], wp_b[1], pass_b[1], r90_b[1]],
        "d60": [visa_b[2], wp_b[2], pass_b[2], r90_b[2]],
        "d90": [visa_b[3], wp_b[3], pass_b[3], r90_b[3]],
    }

    top_employers = employers.annotate(
        wc=Count("employees", filter=Q(employees__is_deleted=False))
    ).filter(wc__gt=0).order_by("-wc")[:8]

    act_map = {}
    for row in ActivityLogModel.objects.filter(created_at__date__gte=last_14).annotate(
        d=TruncDate("created_at")
    ).values("d").annotate(c=Count("id")):
        if row["d"]:
            act_map[row["d"]] = row["c"]
    act_labels, act_data = [], []
    for i in range(14, -1, -1):
        d = today - timedelta(days=i)
        act_labels.append(d.strftime("%d %b"))
        act_data.append(act_map.get(d, 0))

    recent_activities = ActivityLogModel.objects.select_related("user").order_by("-created_at")[:6]

    context = {
        "today": today,
        "stats": stats,
        "alerts": alerts,
        "workflow_types": workflow_types,
        "recent_employees": recent_employees,
        "recent_employers": recent_employers,
        "attention_rows": attention_rows,
        "chart_labels": json.dumps(chart_labels),
        "chart_data": json.dumps(chart_data),
        "hero": hero,
        "kpi": kpi,
        "month_labels": json.dumps(month_labels),
        "finished_by_month": json.dumps(finished_by_month),
        "new_by_month": json.dumps(new_by_month),
        "terminated_by_month": json.dumps(terminated_by_month),
        "wip_labels": json.dumps([n for n, _ in wip_pairs]),
        "wip_data": json.dumps([c for _, c in wip_pairs]),
        "nationality_labels": json.dumps([r["nationality__name"] for r in nat_rows]),
        "nationality_data": json.dumps([r["c"] for r in nat_rows]),
        "doc_expiry": json.dumps(doc_expiry),
        "top_emp_labels": json.dumps([e.name_en[:30] for e in top_employers]),
        "top_emp_data": json.dumps([e.wc for e in top_employers]),
        "act_labels": json.dumps(act_labels),
        "act_data": json.dumps(act_data),
        "recent_activities": recent_activities,
    }
    return render(request, "dashboard/index.html", context)


# ========================
# Group and Team Management
# ========================
@custom_login_required("dashboard_login")
@role_permission_required("view_employermodel")
def group_team_management(request):
    return render(request, "dashboard/group_team_management.html")


# ========================
# Admin Notification Counts (badge refresh)
# ========================
@custom_login_required("dashboard_login")
def admin_notification_counts(request):
    from utils.notifications import get_admin_notification_summary

    summary = get_admin_notification_summary(request)
    return JsonResponse({"total": summary["total"], "counts": summary["counts"]})


# ========================
# Site Settings
# ========================
@custom_login_required("dashboard_login")
def site_settings(request):
    site = SiteModel.objects.first()
    if request.method == "GET":
        context = {"site": site}
        return render(request, "dashboard/site_settings.html", context)
    if request.method == "POST":
        name = request.POST.get("name")
        phone = request.POST.get("phone")
        address = request.POST.get("address")
        email = request.POST.get("email")
        favicon = request.FILES.get("favicon")
        logo = request.FILES.get("logo")
        if not site:
            site = SiteModel.objects.create(
                name=name,
                favicon=favicon,
                logo=logo,
                phone=phone,
                address=address,
                email=email,
            )
            site.save()
        else:
            site.name = name
            site.phone = phone
            site.address = address
            site.email = email
            if favicon:
                if site.favicon:
                    site.favicon.delete(save=False)
                site.favicon = favicon
            if logo:
                if site.logo:
                    site.logo.delete(save=False)
                site.logo = logo
            site.save()
            messages.success(request, UPDATE)
        return redirect("site_settings")


# ========================
# Page Not Found
# ========================
def page_not_found(request):
    return render(request, "dashboard/page_not_found.html", status=404)


# ========================
# Internal Server Error
# ========================
def internal_server_error(request):
    return render(request, "dashboard/internal_server_error.html", status=500)


# ========================
# Under Maintenance
# ========================
def under_maintenance(request):
    return render(request, "dashboard/under_maintenance.html", status=503)


# ========================
# Lock Screen
# ========================
def locked(request):
    request.session["is_locked"] = True
    return redirect("lock_screen")


def lock_screen(request):
    return render(request, "dashboard/lock_screen.html")


def unlock(request):
    if request.method == "POST":
        password = request.POST.get("password")

        user = UserModel.objects.get(email=request.user.email)
        if check_password(password, user.password):
            request.session["is_locked"] = False
            return redirect("dashboard")
        else:
            messages.error(request, "Incorrect password. Please try again.")
            return redirect("lock_screen")
    return redirect("lock_screen")
