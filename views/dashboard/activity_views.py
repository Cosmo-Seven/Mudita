from urllib.parse import urlencode
from datetime import datetime

from django.shortcuts import render

from core.models import ActivityLogModel
from decorators.role_decorator import role_permission_required
from helpers.exports import export_to_excel, filter_queryset_for_export
from helpers.filters import filter_querysets
from utils.decorators import custom_login_required


ACTION_CHOICES = [
    ("view", "View"),
    ("create", "Create"),
    ("update", "Update"),
    ("delete", "Delete"),
    ("restore", "Restore"),
    ("login", "Login"),
    ("logout", "Logout"),
    ("action", "Other"),
]

METHOD_CHOICES = ["GET", "POST", "PUT", "PATCH", "DELETE"]


# ========================
# Activity Log List
# ========================
@custom_login_required("dashboard_login")
@role_permission_required("view_activitylogmodel")
def activity_log_list(request):
    action = request.GET.get("action", "").strip()
    method = request.GET.get("method", "").strip().upper()

    logs = ActivityLogModel.objects.select_related("user").all()
    if action:
        logs = logs.filter(action=action)
    if method:
        logs = logs.filter(method=method)

    filters = filter_querysets(
        request,
        logs,
        search_fields=["user_email", "path", "route_name", "action"],
        date_field="created_at",
        order="-created_at",
    )

    query = {
        key: value
        for key, value in {
            "search": filters["search"],
            "action": action,
            "method": method,
            "entries": request.GET.get("entries", ""),
            "date": filters["date"],
            "date_range": filters["date_range"],
        }.items()
        if value
    }

    context = {
        "logs": filters["page_obj"],
        "action": action,
        "method": method,
        "action_choices": ACTION_CHOICES,
        "method_choices": METHOD_CHOICES,
        "page_query": urlencode(query),
        **filters,
    }
    return render(request, "dashboard/activity_log_list.html", context)


# ========================
# Activity Log Export Excel
# ========================
@custom_login_required("dashboard_login")
@role_permission_required("view_activitylogmodel")
def activity_log_export_excel(request):
    action = request.GET.get("action", "").strip()
    method = request.GET.get("method", "").strip().upper()
    search = request.GET.get("search", "")
    date = request.GET.get("date", "")
    date_range = request.GET.get("date_range", "")

    logs = ActivityLogModel.objects.select_related("user").all()
    if action:
        logs = logs.filter(action=action)
    if method:
        logs = logs.filter(method=method)

    logs = filter_queryset_for_export(
        logs,
        search=search,
        date=date,
        date_range=date_range,
        search_fields=["user_email", "path", "route_name", "action"],
        date_field="created_at",
    ).order_by("-created_at")

    def fmt_datetime(value):
        return value.strftime("%d %b %Y %H:%M:%S") if value else ""

    columns = [
        "No", "Date", "User", "Action", "Method", "Route", "Path", "Status", "IP Address",
    ]
    rows = [
        [
            idx,
            fmt_datetime(log.created_at),
            log.user_email or "",
            log.action.capitalize() if log.action else "",
            log.method or "",
            log.route_name or "",
            log.path or "",
            log.status_code if log.status_code else "",
            log.ip_address or "",
        ]
        for idx, log in enumerate(logs, start=1)
    ]

    filename = f"activity_log_{datetime.now().strftime('%b-%d-%Y')}.xlsx"
    return export_to_excel(filename, columns, rows)
