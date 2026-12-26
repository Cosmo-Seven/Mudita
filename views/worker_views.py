import json
from datetime import datetime
from uuid import UUID

from django.conf import settings
from django.contrib import messages
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from core.models import EmployeeModel, EmployeeRequestModel, PushSubscriptionModel
from decorators.role_decorator import role_permission_required
from helpers.exports import export_to_excel, filter_queryset_for_export
from utils.decorators import custom_login_required


def _employee_for_user(user):
    return EmployeeModel.objects.filter(
        user=user, is_deleted=False
    ).select_related("employer").first()


@custom_login_required("dashboard_login")
def worker_portal(request):
    employee = _employee_for_user(request.user)
    if employee is None or request.user.is_staff:
        return redirect("dashboard")

    requests = employee.requests.filter(is_deleted=False)
    days_until_report = employee.days_until_90day_report
    return render(
        request,
        "worker/portal.html",
        {
            "employee": employee,
            "requests": requests,
            "days_until_report": days_until_report,
            "report_reminder": (
                employee.report_90day_date is not None
                and days_until_report is not None
                and days_until_report <= 14
            ),
            "vapid_public_key": settings.VAPID_PUBLIC_KEY,
            "push_enabled": bool(
                settings.VAPID_PUBLIC_KEY and settings.VAPID_PRIVATE_KEY
            ),
        },
    )


@custom_login_required("dashboard_login")
def worker_profile(request):
    employee = _employee_for_user(request.user)
    if employee is None or request.user.is_staff:
        return redirect("dashboard")
    return render(request, "worker/profile.html", {"employee": employee})


@custom_login_required("dashboard_login")
@require_POST
def subscribe_push(request):
    try:
        payload = json.loads(request.body or "{}")
    except ValueError:
        return JsonResponse({"ok": False, "error": "invalid_json"}, status=400)

    endpoint = (payload.get("endpoint") or "").strip()
    keys = payload.get("keys") or {}
    p256dh = (keys.get("p256dh") or "").strip()
    auth = (keys.get("auth") or "").strip()

    if not endpoint or not p256dh or not auth:
        return JsonResponse({"ok": False, "error": "missing_fields"}, status=400)

    PushSubscriptionModel.objects.update_or_create(
        endpoint=endpoint,
        defaults={
            "user": request.user,
            "p256dh": p256dh,
            "auth": auth,
            "user_agent": (request.META.get("HTTP_USER_AGENT") or "")[:255],
            "is_deleted": False,
            "deleted_at": None,
        },
    )
    return JsonResponse({"ok": True})


@custom_login_required("dashboard_login")
def submit_employee_request(request):
    employee = _employee_for_user(request.user)
    if employee is None or request.user.is_staff:
        return redirect("dashboard")
    if request.method != "POST":
        return redirect("worker_portal")

    request_type = request.POST.get("request_type", "")
    reason = request.POST.get("reason", "").strip()
    desired_job = request.POST.get("desired_job", "").strip()
    valid_types = dict(EmployeeRequestModel.TYPE_CHOICES)
    if request_type not in valid_types or not reason:
        messages.error(request, "Please choose a request type and enter a reason.")
        return redirect("worker_portal")
    if request_type == "job_change" and not desired_job:
        messages.error(request, "Please enter your preferred job or employer.")
        return redirect("worker_portal")

    EmployeeRequestModel.objects.create(
        employee=employee,
        request_type=request_type,
        reason=reason,
        desired_job=desired_job if request_type == "job_change" else "",
        created_by=request.user,
    )
    messages.success(request, "Your request has been submitted.")
    return redirect("worker_portal")


@custom_login_required("dashboard_login")
@role_permission_required("view_employeemodel")
def employee_request_list(request):
    requests = EmployeeRequestModel.objects.filter(
        is_deleted=False, employee__is_deleted=False
    ).select_related("employee", "employee__employer")

    if request.method == "POST":
        try:
            request_id = UUID(request.POST.get("request_id", ""))
        except (TypeError, ValueError):
            raise Http404("Employee request not found.")
        employee_request = get_object_or_404(requests, id=request_id)
        status = request.POST.get("status", "")
        if status not in dict(EmployeeRequestModel.STATUS_CHOICES):
            messages.error(request, "Please choose a valid request status.")
            return redirect("employee_request_list")
        employee_request.status = status
        employee_request.staff_note = request.POST.get("staff_note", "").strip()
        employee_request.reviewed_at = timezone.now()
        employee_request.updated_by = request.user
        employee_request.save(
            update_fields=[
                "status", "staff_note", "reviewed_at", "updated_by", "updated_at"
            ]
        )
        messages.success(request, "The request status has been updated.")
        return redirect("employee_request_list")

    EmployeeRequestModel.objects.filter(
        is_deleted=False,
        request_type="job_change",
        status="pending",
        seen_at__isnull=True,
    ).update(seen_at=timezone.now())

    return render(
        request,
        "dashboard/employee_request_list.html",
        {"employee_requests": requests.order_by("-created_at")},
    )


@custom_login_required("dashboard_login")
@role_permission_required("view_employeemodel")
def employee_request_export_excel(request):
    search = request.GET.get("search", "")
    date = request.GET.get("date", "")
    date_range = request.GET.get("date_range", "")

    requests = EmployeeRequestModel.objects.filter(
        is_deleted=False, employee__is_deleted=False
    ).select_related("employee", "employee__employer")

    requests = filter_queryset_for_export(
        requests,
        search=search,
        date=date,
        date_range=date_range,
        search_fields=["employee__full_name_en", "reason", "desired_job"],
        date_field="created_at",
    ).order_by("-created_at")

    def fmt_datetime(value):
        return value.strftime("%d %b %Y %H:%M") if value else ""

    columns = [
        "No", "Employee", "Employer", "Request Type", "Reason", "Desired Job",
        "Status", "Staff Note", "Reviewed At", "Created At",
    ]
    rows = [
        [
            idx,
            req.employee.full_name_en if req.employee else "",
            req.employee.employer.name_en
            if req.employee and req.employee.employer
            else "",
            req.get_request_type_display(),
            req.reason or "",
            req.desired_job or "",
            req.get_status_display(),
            req.staff_note or "",
            fmt_datetime(req.reviewed_at),
            fmt_datetime(req.created_at),
        ]
        for idx, req in enumerate(requests, start=1)
    ]

    filename = f"employee_request_{datetime.now().strftime('%b-%d-%Y')}.xlsx"
    return export_to_excel(filename, columns, rows)
