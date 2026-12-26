from datetime import datetime
from uuid import UUID

from django.contrib import messages
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from core.models import AccountDeletionRequestModel
from decorators.role_decorator import role_permission_required
from helpers.exports import export_to_excel, filter_queryset_for_export
from utils.decorators import custom_login_required


@custom_login_required("dashboard_login")
@role_permission_required("view_usermodel")
def account_deletion_request_list(request):
    requests = AccountDeletionRequestModel.objects.filter(is_deleted=False)

    if request.method == "POST":
        try:
            request_id = UUID(request.POST.get("request_id", ""))
        except (TypeError, ValueError):
            raise Http404("Account deletion request not found.")

        deletion_request = get_object_or_404(requests, id=request_id)
        status = request.POST.get("status", "")
        if status not in dict(AccountDeletionRequestModel.STATUS_CHOICES):
            messages.error(request, "Please choose a valid request status.")
            return redirect("account_deletion_request_list")

        deletion_request.status = status
        deletion_request.staff_note = request.POST.get("staff_note", "").strip()
        deletion_request.reviewed_at = timezone.now()
        deletion_request.updated_by = request.user
        deletion_request.save(
            update_fields=[
                "status",
                "staff_note",
                "reviewed_at",
                "updated_by",
                "updated_at",
            ]
        )
        messages.success(request, "The account deletion request has been updated.")
        return redirect("account_deletion_request_list")

    AccountDeletionRequestModel.objects.filter(
        is_deleted=False,
        status="pending",
        seen_at__isnull=True,
    ).update(seen_at=timezone.now())

    return render(
        request,
        "dashboard/account_deletion_request_list.html",
        {
            "deletion_requests": requests.order_by("-created_at"),
            "status_choices": AccountDeletionRequestModel.STATUS_CHOICES,
        },
    )


@custom_login_required("dashboard_login")
@role_permission_required("view_usermodel")
def account_deletion_export_excel(request):
    search = request.GET.get("search", "")
    date = request.GET.get("date", "")
    date_range = request.GET.get("date_range", "")

    deletion_requests = filter_queryset_for_export(
        AccountDeletionRequestModel.objects.filter(is_deleted=False),
        search=search,
        date=date,
        date_range=date_range,
        search_fields=["email", "staff_note"],
        date_field="created_at",
    ).order_by("-created_at")

    def fmt_datetime(value):
        return value.strftime("%d %b %Y %H:%M") if value else ""

    columns = ["No", "Email", "Status", "Submitted", "Reviewed At", "Staff Note"]
    rows = [
        [
            idx,
            item.email,
            item.get_status_display(),
            fmt_datetime(item.created_at),
            fmt_datetime(item.reviewed_at),
            item.staff_note or "",
        ]
        for idx, item in enumerate(deletion_requests, start=1)
    ]

    filename = f"account_deletion_{datetime.now().strftime('%b-%d-%Y')}.xlsx"
    return export_to_excel(filename, columns, rows)
