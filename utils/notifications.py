from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from core.models import (
    AccountDeletionRequestModel,
    EmployeeModel,
    EmployeeRequestModel,
)

SUMMARY_ATTR = "_admin_notification_summary"


def _empty_summary():
    return {
        "total": 0,
        "counts": {
            "employee_request_list": 0,
            "resignation_list": 0,
            "account_deletion_request_list": 0,
            "report_90day": 0,
        },
        "items": [],
    }


def get_admin_notification_summary(request):
    """Admin-side notification counts shared by the sidebar badges and the
    header notification bell. A request is counted while it is still pending
    and has not been seen yet; opening the matching list page marks it seen and
    approving/rejecting it removes it from the pending set. Cached on the
    request so the sidebar and header reuse a single set of queries."""
    cached = getattr(request, SUMMARY_ATTR, None)
    if cached is not None:
        return cached

    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated or not user.is_staff:
        summary = _empty_summary()
        setattr(request, SUMMARY_ATTR, summary)
        return summary

    worker_requests = EmployeeRequestModel.objects.filter(
        is_deleted=False,
        request_type="job_change",
        status="pending",
        seen_at__isnull=True,
        employee__is_deleted=False,
    ).count()
    resignations = EmployeeRequestModel.objects.filter(
        is_deleted=False,
        request_type="resignation",
        status="pending",
        seen_at__isnull=True,
        employee__is_deleted=False,
    ).count()
    account_deletions = AccountDeletionRequestModel.objects.filter(
        is_deleted=False,
        status="pending",
        seen_at__isnull=True,
    ).count()

    window_days = getattr(settings, "NINETY_DAY_NOTIFY_WINDOW_DAYS", 21)
    today = timezone.localdate()
    report_90day = EmployeeModel.objects.filter(
        is_deleted=False,
        report_90day_date__isnull=False,
        report_90day_date__gte=today,
        report_90day_date__lte=today + timedelta(days=window_days),
    ).count()

    summary = {
        "counts": {
            "employee_request_list": worker_requests,
            "resignation_list": resignations,
            "account_deletion_request_list": account_deletions,
            "report_90day": report_90day,
        },
        "items": [
            {
                "key": "employee_request_list",
                "label": "worker_requests",
                "icon": "ti ti-message-report",
                "url_name": "employee_request_list",
                "count": worker_requests,
            },
            {
                "key": "resignation_list",
                "label": "resignations",
                "icon": "ti ti-user-minus",
                "url_name": "resignation_list",
                "count": resignations,
            },
            {
                "key": "account_deletion_request_list",
                "label": "account_deletion_requests",
                "icon": "ti ti-user-x",
                "url_name": "account_deletion_request_list",
                "count": account_deletions,
            },
            {
                "key": "report_90day",
                "label": "90day_report_due",
                "icon": "ti ti-calendar-exclamation",
                "url_name": "employee_list",
                "count": report_90day,
            },
        ],
    }
    summary["items"] = [item for item in summary["items"] if item["count"]]
    summary["total"] = sum(item["count"] for item in summary["items"])

    setattr(request, SUMMARY_ATTR, summary)
    return summary


def notifications(request):
    return {"admin_notification_summary": get_admin_notification_summary(request)}
