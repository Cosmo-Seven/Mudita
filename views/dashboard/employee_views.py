from django.contrib import messages
from django.shortcuts import render, redirect, get_object_or_404
from datetime import date, datetime, timedelta
from uuid import UUID
from django.db import models
from django.db import transaction
from django.db.models import Prefetch
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.contrib.auth.password_validation import validate_password
from django.http import Http404
from django.urls import reverse
from django.utils import timezone
from utils.decorators import custom_login_required
from decorators.role_decorator import role_permission_required
from helpers.filters import filter_querysets
from helpers.exports import export_to_pdf, export_to_excel, filter_queryset_for_export
from helpers.employee_import import import_employees, read_employee_rows
from helpers.phone import format_mm_phone
from constants.message import CREATE, UPDATE, DELETE
from core.models import (
    EmployeeModel,
    EmployeeProfileModel,
    EmployerModel,
    NationalityModel,
    AddressModel,
    DocumentTypeModel,
    EmployeeRequestModel,
    Employee90DayReportModel,
    EmployeePakanModel,
    EmployeeRedPassportModel,
    WorkflowTypeModel,
    EmployeeWorkflowModel,
    UserModel,
)
from django.core.paginator import Paginator
from django.core.cache import cache
from django.utils.dateparse import parse_date
from django.views.decorators.http import require_POST
from views.dashboard.workflow_job_views import ensure_default_workflow_types


def _worker_account_input(request, employee=None):
    email = request.POST.get("login_email", "").strip()
    password = request.POST.get("worker_password", "")
    user = employee.user if employee else None
    if user and not email:
        email = user.email
    if not email:
        if password:
            messages.error(request, "Enter a login email to set a worker password.")
            return None
        return "", ""

    try:
        validate_email(email)
    except ValidationError:
        messages.error(request, "Enter a valid worker login email.")
        return None

    duplicate_users = UserModel.objects.filter(email__iexact=email)
    if user:
        duplicate_users = duplicate_users.exclude(pk=user.pk)
    if duplicate_users.exists():
        messages.error(request, "That email address is already used by another account.")
        return None
    if not user and not password:
        messages.error(request, "Set an initial password to create the worker login.")
        return None
    if password:
        account = UserModel(
            username=employee.full_name_en if employee else request.POST.get("full_name_en", "")
        )
        try:
            validate_password(password, user=account)
        except ValidationError as error:
            messages.error(request, " ".join(error.messages))
            return None
    return email, password


def _save_worker_account(employee, email, password):
    if not email:
        return
    if employee.user:
        user = employee.user
        user.email = email
        user.username = employee.full_name_en
        if password:
            user.set_password(password)
        user.save()
    else:
        user = UserModel.objects.create_user(
            email=email,
            username=employee.full_name_en,
            password=password,
            is_active=True,
            is_staff=False,
            is_superuser=False,
        )
        employee.user = user
    employee.login_email = email
    employee.save(update_fields=["user", "login_email", "updated_at"])


def _save_employee_home_address(request, employee):
    fields = ("address_line", "province", "district", "sub_district", "postal_code")
    if not any(field in request.POST for field in fields):
        return

    address_data = {field: request.POST.get(field, "").strip() for field in fields}
    address = (
        employee.addresses.filter(address_type="home")
        .order_by("created_at")
        .first()
    )
    if address:
        for field, value in address_data.items():
            setattr(address, field, value)
        address.updated_by = request.user
        address.save()
    elif any(address_data.values()):
        employee.addresses.create(
            address_type="home",
            created_by=request.user,
            **address_data,
        )


def _save_employee_profile(request, employee):
    profile, _ = EmployeeProfileModel.objects.get_or_create(employee=employee)
    profile_fields = (
        "title_th", "name_th", "prefix_en", "name_suffix_en", "height_cm",
        "weight_kg", "father_name", "mother_name", "gender", "date_of_birth",
        "passport_issue_place", "passport_issue_date", "visa_type",
        "visa_issue_place", "visa_stamp_date", "visa_number", "job_position",
        "job_description", "ra_number", "pakan_expiry_date",
        "application_number", "worker_employer_code", "bank_name",
        "bank_account_number", "worker_reference_number",
    )
    nullable_fields = {
        "height_cm", "weight_kg", "date_of_birth", "passport_issue_date",
        "visa_stamp_date", "pakan_expiry_date",
    }
    for field in profile_fields:
        if field in request.POST:
            value = request.POST.get(field)
            if field in nullable_fields and not value:
                value = None
            setattr(profile, field, value)
    if "phone" in request.POST:
        profile.phone = format_mm_phone(request.POST.get("phone"))
    if "nationality" in request.POST:
        profile.nationality_id = request.POST.get("nationality") or None
    if request.FILES.get("photo"):
        if profile.photo:
            profile.photo.delete(save=False)
        profile.photo = request.FILES["photo"]
    profile.updated_by = request.user
    profile.save()
    return profile


NINETY_DAY_INTERVAL = timedelta(days=90)


def _record_90day_report(request, employee):
    """Edit form မှ 90-day report ရက်စွဲ အသစ် ထည့်ပါက record သိမ်းပြီး
    နောက်တစ်ကြိမ် report ရက် (အသစ်ဆုံးရက်စွဲ + 90 ရက်) ကို အလိုအလျောက် တွက်သည်."""
    raw_date = (request.POST.get("report_90day_new_date") or "").strip()
    if raw_date:
        report_date = parse_date(raw_date)
        if report_date:
            Employee90DayReportModel.objects.get_or_create(
                employee=employee,
                report_date=report_date,
                defaults={"created_by": request.user},
            )

    latest = (
        employee.report_90day_records.order_by("-report_date")
        .values_list("report_date", flat=True)
        .first()
    )
    if latest:
        employee.report_90day_date = latest + NINETY_DAY_INTERVAL


def _record_pakan_renewal(request, employee):
    """Edit form မှ အာမခံ (Pakan) သက်တမ်းတိုး ရက်စွဲ အသစ် ထည့်ပါက history record သိမ်းသည်."""
    raw_date = (request.POST.get("pakan_renew_date") or "").strip()
    if not raw_date:
        return
    renew_date = parse_date(raw_date)
    if not renew_date:
        return
    expiry_date = parse_date((request.POST.get("pakan_renew_expiry") or "").strip())
    if not expiry_date:
        expiry_date = employee.profile.pakan_expiry_date
    EmployeePakanModel.objects.get_or_create(
        employee=employee,
        renew_date=renew_date,
        defaults={"expiry_date": expiry_date, "created_by": request.user},
    )


def _record_red_passport_exchange(request, employee):
    """Edit form မှ Red Passport လဲလှယ်သည့် ရက်စွဲ ထည့်ပါက history record သိမ်းသည်."""
    raw_date = (request.POST.get("red_passport_exchange_date") or "").strip()
    if not raw_date:
        return
    exchange_date = parse_date(raw_date)
    if not exchange_date:
        return
    EmployeeRedPassportModel.objects.get_or_create(
        employee=employee,
        exchange_date=exchange_date,
        defaults={
            "old_passport_expiry_date": employee.passport_expiry_date,
            "new_passport_number": employee.new_passport_number,
            "new_passport_expiry_date": employee.new_passport_expiry_date,
            "created_by": request.user,
        },
    )


@custom_login_required("dashboard_login")
@role_permission_required("view_employeemodel")
def employee_preview(request, pk):
    employee = get_object_or_404(EmployeeModel, id=pk)
    doc_types = DocumentTypeModel.objects.filter(applies_to__in=["employee", "both"]).order_by("created_at")

    # doc_type.code -> uploaded DocumentModel (upload ရှိရင်ပဲ dict ထဲ ပါမယ်)
    documents = {d.doc_type.code: d for d in employee.documents.select_related("doc_type")}

    context = {
        "employee": employee,
        "doc_types": doc_types,
        "documents": documents,
        "report_90day_records": employee.report_90day_records.order_by("-report_date"),
    }
    return render(request, "dashboard/components/employee_preview_modal_content.html", context)

# ========================
# Employee List
# ========================
@custom_login_required("dashboard_login")
@role_permission_required("view_employeemodel")
def employee_list(request):
    employees = (
        EmployeeModel.objects.filter(is_deleted=False)
        .exclude(status="terminated")
        .select_related("employer", "employee_details", "employee_details__nationality")
        .prefetch_related("addresses")
    )

    search = request.GET.get("search", "")
    nationality_id = request.GET.get("nationality", "")
    insurance_type = request.GET.get("insurance_type", "")
    pink_card = request.GET.get("pink_card", "")          # "yes" / "no"
    passport_status = request.GET.get("passport_status", "")   # valid/expiring_soon/expired
    visa_status = request.GET.get("visa_status", "")
    bank_status = request.GET.get("bank_status", "")       # "yes" / "no"
    employer_id = request.GET.get("employer", "")
    passport_country = request.GET.get("passport_country", "")
    province = request.GET.get("province", "")
    district = request.GET.get("district", "")
    sub_district = request.GET.get("sub_district", "")
    if employer_id:
        try:
            employer_id = UUID(employer_id)
        except ValueError:
            messages.error(request, "Select a valid employer.")
            employer_id = ""

    expiry_date_filters = {
        "work_permit_expiry_range": "work_permit_expiry_date",
        "visa_expiry_range": "visa_expiry_date",
    }
    expiry_dates = {}
    for parameter, field in expiry_date_filters.items():
        raw_value = request.GET.get(parameter, "")
        if not raw_value:
            continue

        date_parts = [part.strip() for part in raw_value.split(" to ")]
        parsed_dates = [parse_date(part) for part in date_parts]
        if len(parsed_dates) not in (1, 2) or any(parsed_date is None for parsed_date in parsed_dates):
            messages.error(request, f"Invalid date for {parameter.replace('_', ' ')}.")
            continue
        if len(parsed_dates) == 2 and parsed_dates[0] > parsed_dates[1]:
            messages.error(request, f"Invalid date range for {parameter.replace('_', ' ')}.")
            continue

        expiry_dates[parameter] = raw_value
        lookup = "range" if len(parsed_dates) == 2 else "exact"
        value = parsed_dates if lookup == "range" else parsed_dates[0]
        employees = employees.filter(**{f"{field}__{lookup}": value})

    view_mode = request.GET.get("view", "table")
    per_page = int(request.GET.get("per_page", 25))

    if search:
        employees = employees.filter(
            models.Q(full_name_en__icontains=search)
            | models.Q(employee_details__name_th__icontains=search)
            | models.Q(employee_number__icontains=search)
            | models.Q(passport_number__icontains=search)
            | models.Q(work_permit_number__icontains=search)
            | models.Q(employer__name_en__icontains=search)
        )

    if nationality_id:
        employees = employees.filter(employee_details__nationality_id=nationality_id)

    if employer_id:
        employees = employees.filter(employer_id=employer_id)

    if passport_country == "myanmar":
        employees = employees.filter(
            models.Q(employee_details__nationality__name__icontains="Myanmar")
            | models.Q(employee_details__nationality__name__icontains="Burma")
            | models.Q(employee_details__nationality__country_code__iexact="MM")
            | models.Q(employee_details__nationality__country_code__iexact="MMR")
        )
    elif passport_country == "cambodia":
        employees = employees.filter(
            models.Q(employee_details__nationality__name__icontains="Cambodia")
            | models.Q(employee_details__nationality__country_code__iexact="KH")
            | models.Q(employee_details__nationality__country_code__iexact="KHM")
        )

    if insurance_type:
        employees = employees.filter(employer__insurance_type=insurance_type)

    if pink_card == "yes":
        employees = (
            employees.exclude(pink_card_number__isnull=True)
            .exclude(pink_card_number="")
            .exclude(pink_card_number__iexact="false")
        )
    elif pink_card == "no":
        employees = employees.filter(
            models.Q(pink_card_number__isnull=True)
            | models.Q(pink_card_number="")
            | models.Q(pink_card_number__iexact="false")
        )

    if bank_status == "yes":
        employees = employees.exclude(
            employee_details__bank_account_number__isnull=True
        ).exclude(employee_details__bank_account_number="")
    elif bank_status == "no":
        employees = employees.filter(
            models.Q(employee_details__bank_account_number__isnull=True)
            | models.Q(employee_details__bank_account_number="")
        )

    if passport_status:
        today = date.today()
        if passport_status == "expired":
            employees = employees.filter(passport_expiry_date__lt=today)
        elif passport_status == "expiring_soon":
            employees = employees.filter(
                passport_expiry_date__gte=today,
                passport_expiry_date__lte=today + timedelta(days=90),
            )
        elif passport_status == "valid":
            employees = employees.filter(passport_expiry_date__gt=today + timedelta(days=90))

    if visa_status:
        today = date.today()
        if visa_status == "expired":
            employees = employees.filter(visa_expiry_date__lt=today)
        elif visa_status == "expiring_soon":
            employees = employees.filter(
                visa_expiry_date__gte=today,
                visa_expiry_date__lte=today + timedelta(days=90),
            )
        elif visa_status == "valid":
            employees = employees.filter(visa_expiry_date__gt=today + timedelta(days=90))

    if province:
        employees = employees.filter(addresses__address_type="home", addresses__province=province)
    if district:
        employees = employees.filter(addresses__address_type="home", addresses__district=district)
    if sub_district:
        employees = employees.filter(addresses__address_type="home", addresses__sub_district=sub_district)

    employees = employees.distinct().order_by("-created_at")

    paginator = Paginator(employees, per_page)
    page_obj = paginator.get_page(request.GET.get("page", 1))

    # ===== Workflow status badges for card view =====
    # For each employee on the current page, collect which workflows they are
    # enrolled in so the card can show clickable "Processing" badges that link
    # to the matching workflow dashboard (filtered to that employee).
    ensure_default_workflow_types()
    all_workflow_types = WorkflowTypeModel.objects.filter(
        is_deleted=False
    ).order_by("order", "name")

    page_employee_ids = [emp.id for emp in page_obj.object_list]
    employee_workflow_map = {}
    if page_employee_ids:
        wf_rows = (
            EmployeeWorkflowModel.objects.filter(
                employee_id__in=page_employee_ids,
                is_deleted=False,
            )
            .exclude(status="finished")
            .select_related("workflow_type")
            .values_list(
                "employee_id",
                "workflow_type__code",
                "workflow_type__name",
                "workflow_type__icon",
                "status",
            )
        )
        for emp_id, wf_code, wf_name, wf_icon, wf_status in wf_rows:
            employee_workflow_map.setdefault(emp_id, []).append({
                "code": wf_code,
                "name": wf_name,
                "icon": wf_icon,
                "status": wf_status,
            })

    current = page_obj.number
    total_pages = paginator.num_pages
    if total_pages <= 5:
        page_range = range(1, total_pages + 1)
    elif current <= 3:
        page_range = [1, 2, 3, 4, "...", total_pages]
    elif current >= total_pages - 2:
        page_range = [1, "...", total_pages - 3, total_pages - 2, total_pages - 1, total_pages]
    else:
        page_range = [1, "...", current - 1, current, current + 1, "...", total_pages]

    query_params = request.GET.copy()
    query_params.pop("page", None)

    context = {
        "employees": page_obj,
        "page_obj": page_obj,
        "paginator": paginator,
        "page_range": page_range,
        "page_query": query_params.urlencode(),
        "total_count": paginator.count,
        "nationalities": cache.get_or_set(
            "filter_opts:nationalities",
            lambda: list(NationalityModel.objects.all().order_by("name")),
            300,
        ),
        "employers": cache.get_or_set(
            "filter_opts:employers",
            lambda: list(EmployerModel.objects.filter(is_deleted=False).order_by("name_en")),
            300,
        ),
        "insurance_types": cache.get_or_set(
            "filter_opts:employer_insurance_types",
            lambda: list(
                EmployerModel.objects.exclude(insurance_type="")
                .values_list("insurance_type", flat=True)
                .distinct()
            ),
            300,
        ),
        "view_mode": view_mode,
        "per_page": per_page,
        "search": search,
        "expiry_dates": {
            parameter: request.GET.get(parameter, "")
            for parameter in expiry_date_filters
        },
        "querystring": request.GET.urlencode(),
        "export_columns": [(key, label) for key, label, _ in EMPLOYEE_EXPORT_COLUMNS],
        "workflow_types": all_workflow_types,
        "employee_workflow_map": employee_workflow_map,
    }

    context["provinces"] = cache.get_or_set(
        "filter_opts:provinces",
        lambda: list(AddressModel.objects.filter(address_type="home").exclude(province="")
                     .values_list("province", flat=True).distinct().order_by("province")),
        300,
    )
    context["districts"] = cache.get_or_set(
        "filter_opts:districts",
        lambda: list(AddressModel.objects.filter(address_type="home").exclude(district="")
                     .values_list("district", flat=True).distinct().order_by("district")),
        300,
    )
    context["sub_districts"] = cache.get_or_set(
        "filter_opts:sub_districts",
        lambda: list(AddressModel.objects.filter(address_type="home").exclude(sub_district="")
                     .values_list("sub_district", flat=True).distinct().order_by("sub_district")),
        300,
    )

    return render(request, "dashboard/employee_list.html", context)


# ========================
# Resignation Requests (admin review → terminate)
# ========================
@custom_login_required("dashboard_login")
@role_permission_required("view_employeemodel")
def resignation_list(request):
    resignations = (
        EmployeeRequestModel.objects.filter(
            is_deleted=False,
            request_type="resignation",
            employee__is_deleted=False,
        )
        .select_related("employee", "employee__employer")
    )

    if request.method == "POST":
        try:
            request_id = UUID(request.POST.get("request_id", ""))
        except (TypeError, ValueError):
            raise Http404("Resignation request not found.")

        resignation = get_object_or_404(resignations, id=request_id)
        action = request.POST.get("action", "")
        if action not in ("terminate", "reject"):
            messages.error(request, "Choose a valid action.")
            return redirect("resignation_list")

        resignation.staff_note = request.POST.get("staff_note", "").strip()
        resignation.reviewed_at = timezone.now()
        resignation.updated_by = request.user
        resignation.status = "approved" if action == "terminate" else "rejected"
        resignation.save(
            update_fields=[
                "status",
                "staff_note",
                "reviewed_at",
                "updated_by",
                "updated_at",
            ]
        )

        if action == "terminate":
            employee = resignation.employee
            employee.status = "terminated"
            employee.updated_by = request.user
            employee.save(update_fields=["status", "updated_by", "updated_at"])
            messages.success(request, f"{employee.full_name_en} has been terminated.")
        else:
            messages.success(request, "The resignation request has been rejected.")

        return redirect("resignation_list")

    EmployeeRequestModel.objects.filter(
        is_deleted=False,
        request_type="resignation",
        status="pending",
        seen_at__isnull=True,
    ).update(seen_at=timezone.now())

    status = request.GET.get("status", "")
    if status in dict(EmployeeRequestModel.STATUS_CHOICES):
        resignations = resignations.filter(status=status)

    context = {
        "resignations": resignations.order_by("-created_at"),
        "total_count": resignations.count(),
        "status_filter": status,
        "status_choices": EmployeeRequestModel.STATUS_CHOICES,
    }
    return render(request, "dashboard/resignation_list.html", context)


@custom_login_required("dashboard_login")
@role_permission_required("view_employeemodel")
def resignation_export_excel(request):
    search = request.GET.get("search", "")
    date = request.GET.get("date", "")
    date_range = request.GET.get("date_range", "")

    resignations = EmployeeRequestModel.objects.filter(
        is_deleted=False,
        request_type="resignation",
        employee__is_deleted=False,
    ).select_related("employee", "employee__employer")

    status = request.GET.get("status", "")
    if status in dict(EmployeeRequestModel.STATUS_CHOICES):
        resignations = resignations.filter(status=status)

    resignations = filter_queryset_for_export(
        resignations,
        search=search,
        date=date,
        date_range=date_range,
        date_field="created_at",
        search_fields=[
            "employee__full_name_en",
            "employee__employee_number",
            "employee__passport_number",
        ],
    ).order_by("-created_at")

    def fmt_dt(value):
        return value.strftime("%d %b %Y %H:%M") if value else ""

    columns = [
        "No", "Employee", "Employer", "Job Position", "Reason",
        "Staff Note", "Status", "Submitted At", "Reviewed At",
    ]

    rows = [
        [
            idx,
            (
                f"{item.employee.profile.prefix_en or ''} {item.employee.full_name_en}".strip()
                if item.employee.profile
                else item.employee.full_name_en
            ),
            item.employee.employer.name_en if item.employee.employer else "",
            item.employee.profile.job_position if item.employee.profile else "",
            item.reason or "",
            item.staff_note or "",
            item.get_status_display(),
            fmt_dt(item.created_at),
            fmt_dt(item.reviewed_at),
        ]
        for idx, item in enumerate(resignations, start=1)
    ]

    filename = f"resignation_{datetime.now().strftime('%b-%d-%Y')}.xlsx"
    return export_to_excel(filename, columns, rows)


# ========================
# Terminated Employees
# ========================
@custom_login_required("dashboard_login")
@role_permission_required("view_employeemodel")
def termination_list(request):
    employees = (
        EmployeeModel.objects.filter(is_deleted=False, status="terminated")
        .select_related("employer", "employee_details", "employee_details__nationality")
        .prefetch_related(
            Prefetch(
                "requests",
                queryset=EmployeeRequestModel.objects.filter(
                    request_type="resignation", status="approved"
                ).order_by("-reviewed_at"),
                to_attr="approved_resignations",
            )
        )
    )

    search = request.GET.get("search", "")
    employer_id = request.GET.get("employer", "")
    if employer_id:
        try:
            employer_id = UUID(employer_id)
        except ValueError:
            messages.error(request, "Select a valid employer.")
            employer_id = ""

    if search:
        employees = employees.filter(
            models.Q(full_name_en__icontains=search)
            | models.Q(employee_details__name_th__icontains=search)
            | models.Q(passport_number__icontains=search)
            | models.Q(employer__name_en__icontains=search)
        )
    if employer_id:
        employees = employees.filter(employer_id=employer_id)

    employees = employees.order_by("-updated_at")

    per_page = 25
    paginator = Paginator(employees, per_page)
    page_obj = paginator.get_page(request.GET.get("page", 1))

    current = page_obj.number
    total_pages = paginator.num_pages
    if total_pages <= 5:
        page_range = range(1, total_pages + 1)
    elif current <= 3:
        page_range = [1, 2, 3, 4, "...", total_pages]
    elif current >= total_pages - 2:
        page_range = [1, "...", total_pages - 3, total_pages - 2, total_pages - 1, total_pages]
    else:
        page_range = [1, "...", current - 1, current, current + 1, "...", total_pages]

    query_params = request.GET.copy()
    query_params.pop("page", None)

    context = {
        "employees": page_obj,
        "page_obj": page_obj,
        "paginator": paginator,
        "page_range": page_range,
        "page_query": query_params.urlencode(),
        "total_count": paginator.count,
        "search": search,
        "employers": EmployerModel.objects.filter(is_deleted=False).order_by("name_en"),
    }
    return render(request, "dashboard/termination_list.html", context)


@custom_login_required("dashboard_login")
@role_permission_required("view_employeemodel")
def termination_export_excel(request):
    search = request.GET.get("search", "")
    date = request.GET.get("date", "")
    date_range = request.GET.get("date_range", "")
    employer_id = request.GET.get("employer", "")
    if employer_id:
        try:
            employer_id = UUID(employer_id)
        except ValueError:
            employer_id = ""

    employees = filter_queryset_for_export(
        EmployeeModel.objects.filter(is_deleted=False, status="terminated")
        .select_related("employer", "employee_details", "employee_details__nationality")
        .prefetch_related(
            Prefetch(
                "requests",
                queryset=EmployeeRequestModel.objects.filter(
                    request_type="resignation", status="approved"
                ).order_by("-reviewed_at"),
                to_attr="approved_resignations",
            )
        ),
        search=search,
        date=date,
        date_range=date_range,
        date_field="created_at",
        search_fields=[
            "full_name_en",
            "employee_details__name_th",
            "passport_number",
            "employer__name_en",
        ],
    )

    if employer_id:
        employees = employees.filter(employer_id=employer_id)

    employees = employees.order_by("-updated_at")

    def fmt_date(value):
        return value.strftime("%d %b %Y") if value else ""

    columns = [
        "No", "Employee", "Employee No", "Employer", "Passport No.",
        "Job Position", "Termination Date", "Status",
    ]

    rows = [
        [
            idx,
            (
                f"{e.profile.prefix_en or ''} {e.full_name_en}".strip()
                if e.profile
                else e.full_name_en
            ),
            e.employee_number or "",
            e.employer.name_en if e.employer else "",
            e.passport_number or "",
            e.profile.job_position if e.profile else "",
            fmt_date(e.approved_resignations[0].reviewed_at)
            if e.approved_resignations and e.approved_resignations[0].reviewed_at
            else "",
            e.get_status_display(),
        ]
        for idx, e in enumerate(employees, start=1)
    ]

    filename = f"termination_{datetime.now().strftime('%b-%d-%Y')}.xlsx"
    return export_to_excel(filename, columns, rows)


# ========================
# Pakan (Insurance) List & History
# ========================
@custom_login_required("dashboard_login")
@role_permission_required("view_employeemodel")
def pakan_list(request):
    employees = (
        EmployeeModel.objects.filter(is_deleted=False)
        .select_related("employer", "employee_details", "employee_details__nationality")
    )

    search = request.GET.get("search", "")
    pakan_status = request.GET.get("pakan_status", "")   # valid/expiring_soon/expired/none
    employer_id = request.GET.get("employer", "")
    if employer_id:
        try:
            employer_id = UUID(employer_id)
        except ValueError:
            messages.error(request, "Select a valid employer.")
            employer_id = ""

    if search:
        employees = employees.filter(
            models.Q(full_name_en__icontains=search)
            | models.Q(employee_details__name_th__icontains=search)
            | models.Q(employee_number__icontains=search)
            | models.Q(pakan_number__icontains=search)
            | models.Q(passport_number__icontains=search)
            | models.Q(employer__name_en__icontains=search)
        )
    if employer_id:
        employees = employees.filter(employer_id=employer_id)

    today = date.today()
    if pakan_status == "expired":
        employees = employees.filter(employee_details__pakan_expiry_date__lt=today)
    elif pakan_status == "expiring_soon":
        employees = employees.filter(
            employee_details__pakan_expiry_date__gte=today,
            employee_details__pakan_expiry_date__lte=today + timedelta(days=90),
        )
    elif pakan_status == "valid":
        employees = employees.filter(
            employee_details__pakan_expiry_date__gt=today + timedelta(days=90)
        )
    elif pakan_status == "none":
        employees = employees.filter(
            models.Q(employee_details__pakan_expiry_date__isnull=True)
            | models.Q(pakan_number__isnull=True)
            | models.Q(pakan_number="")
        )

    employees = employees.order_by("-created_at")

    per_page = int(request.GET.get("per_page", 25))
    paginator = Paginator(employees, per_page)
    page_obj = paginator.get_page(request.GET.get("page", 1))

    current = page_obj.number
    total_pages = paginator.num_pages
    if total_pages <= 5:
        page_range = range(1, total_pages + 1)
    elif current <= 3:
        page_range = [1, 2, 3, 4, "...", total_pages]
    elif current >= total_pages - 2:
        page_range = [1, "...", total_pages - 3, total_pages - 2, total_pages - 1, total_pages]
    else:
        page_range = [1, "...", current - 1, current, current + 1, "...", total_pages]

    query_params = request.GET.copy()
    query_params.pop("page", None)

    context = {
        "employees": page_obj,
        "page_obj": page_obj,
        "paginator": paginator,
        "page_range": page_range,
        "page_query": query_params.urlencode(),
        "total_count": paginator.count,
        "search": search,
        "pakan_status": pakan_status,
        "employers": EmployerModel.objects.filter(is_deleted=False).order_by("name_en"),
        "querystring": request.GET.urlencode(),
    }
    return render(request, "dashboard/pakan_list.html", context)


@custom_login_required("dashboard_login")
@role_permission_required("view_employeemodel")
def pakan_export_excel(request):
    search = request.GET.get("search", "")
    date = request.GET.get("date", "")
    date_range = request.GET.get("date_range", "")
    pakan_status = request.GET.get("pakan_status", "")
    employer_id = request.GET.get("employer", "")
    if employer_id:
        try:
            employer_id = UUID(employer_id)
        except ValueError:
            employer_id = ""

    employees = filter_queryset_for_export(
        EmployeeModel.objects.filter(is_deleted=False).select_related(
            "employer", "employee_details", "employee_details__nationality"
        ),
        search=search,
        date=date,
        date_range=date_range,
        date_field="created_at",
        search_fields=[
            "full_name_en",
            "employee_details__name_th",
            "employee_number",
            "pakan_number",
            "passport_number",
            "employer__name_en",
        ],
    )

    if employer_id:
        employees = employees.filter(employer_id=employer_id)

    today = datetime.now().date()
    if pakan_status == "expired":
        employees = employees.filter(employee_details__pakan_expiry_date__lt=today)
    elif pakan_status == "expiring_soon":
        employees = employees.filter(
            employee_details__pakan_expiry_date__gte=today,
            employee_details__pakan_expiry_date__lte=today + timedelta(days=90),
        )
    elif pakan_status == "valid":
        employees = employees.filter(
            employee_details__pakan_expiry_date__gt=today + timedelta(days=90)
        )
    elif pakan_status == "none":
        employees = employees.filter(
            models.Q(employee_details__pakan_expiry_date__isnull=True)
            | models.Q(pakan_number__isnull=True)
            | models.Q(pakan_number="")
        )

    employees = employees.order_by("-created_at")

    def fmt_date(value):
        return value.strftime("%d %b %Y") if value else ""

    def pakan_label(employee):
        if not employee.pakan_number:
            return "Missing"
        return {
            "expired": "Expired",
            "expiring_soon": "Expiring soon",
            "valid": "Valid",
        }.get(employee.pakan_status, "-")

    columns = [
        "No", "Employee", "Employee No", "Employer", "Pakan No.",
        "Pakan Expiry Date", "Status",
    ]

    rows = [
        [
            idx,
            (
                f"{e.profile.prefix_en or ''} {e.full_name_en}".strip()
                if e.profile
                else e.full_name_en
            ),
            e.employee_number or "",
            e.employer.name_en if e.employer else "",
            e.pakan_number or "",
            fmt_date(e.profile.pakan_expiry_date) if e.profile else "",
            pakan_label(e),
        ]
        for idx, e in enumerate(employees, start=1)
    ]

    filename = f"pakan_{datetime.now().strftime('%b-%d-%Y')}.xlsx"
    return export_to_excel(filename, columns, rows)


@custom_login_required("dashboard_login")
@role_permission_required("view_employeemodel")
def pakan_history(request, pk):
    employee = get_object_or_404(EmployeeModel, id=pk)
    records = employee.pakan_records.select_related("created_by").order_by("-renew_date")
    context = {
        "employee": employee,
        "records": records,
    }
    return render(request, "dashboard/pakan_history.html", context)


# ========================
# Red Passport Exchange List & History
# ========================
@custom_login_required("dashboard_login")
@role_permission_required("view_employeemodel")
def red_passport_list(request):
    employees = (
        EmployeeModel.objects.filter(is_deleted=False)
        .select_related("employer", "employee_details", "employee_details__nationality")
    )

    search = request.GET.get("search", "")
    rp_status = request.GET.get("rp_status", "")   # valid/expiring_soon/expired/none
    employer_id = request.GET.get("employer", "")
    if employer_id:
        try:
            employer_id = UUID(employer_id)
        except ValueError:
            messages.error(request, "Select a valid employer.")
            employer_id = ""

    if search:
        employees = employees.filter(
            models.Q(full_name_en__icontains=search)
            | models.Q(employee_details__name_th__icontains=search)
            | models.Q(employee_number__icontains=search)
            | models.Q(new_passport_number__icontains=search)
            | models.Q(passport_number__icontains=search)
            | models.Q(employer__name_en__icontains=search)
        )
    if employer_id:
        employees = employees.filter(employer_id=employer_id)

    today = date.today()
    if rp_status == "expired":
        employees = employees.filter(new_passport_expiry_date__lt=today)
    elif rp_status == "expiring_soon":
        employees = employees.filter(
            new_passport_expiry_date__gte=today,
            new_passport_expiry_date__lte=today + timedelta(days=90),
        )
    elif rp_status == "valid":
        employees = employees.filter(new_passport_expiry_date__gt=today + timedelta(days=90))
    elif rp_status == "none":
        employees = employees.filter(
            models.Q(new_passport_number__isnull=True) | models.Q(new_passport_number="")
        )

    employees = employees.order_by("-created_at")

    per_page = int(request.GET.get("per_page", 25))
    paginator = Paginator(employees, per_page)
    page_obj = paginator.get_page(request.GET.get("page", 1))

    current = page_obj.number
    total_pages = paginator.num_pages
    if total_pages <= 5:
        page_range = range(1, total_pages + 1)
    elif current <= 3:
        page_range = [1, 2, 3, 4, "...", total_pages]
    elif current >= total_pages - 2:
        page_range = [1, "...", total_pages - 3, total_pages - 2, total_pages - 1, total_pages]
    else:
        page_range = [1, "...", current - 1, current, current + 1, "...", total_pages]

    query_params = request.GET.copy()
    query_params.pop("page", None)

    context = {
        "employees": page_obj,
        "page_obj": page_obj,
        "paginator": paginator,
        "page_range": page_range,
        "page_query": query_params.urlencode(),
        "total_count": paginator.count,
        "search": search,
        "rp_status": rp_status,
        "employers": EmployerModel.objects.filter(is_deleted=False).order_by("name_en"),
        "querystring": request.GET.urlencode(),
    }
    return render(request, "dashboard/red_passport_list.html", context)


@custom_login_required("dashboard_login")
@role_permission_required("view_employeemodel")
def red_passport_export_excel(request):
    search = request.GET.get("search", "")
    date = request.GET.get("date", "")
    date_range = request.GET.get("date_range", "")
    rp_status = request.GET.get("rp_status", "")
    employer_id = request.GET.get("employer", "")
    if employer_id:
        try:
            employer_id = UUID(employer_id)
        except ValueError:
            employer_id = ""

    employees = filter_queryset_for_export(
        EmployeeModel.objects.filter(is_deleted=False).select_related(
            "employer", "employee_details", "employee_details__nationality"
        ),
        search=search,
        date=date,
        date_range=date_range,
        date_field="created_at",
        search_fields=[
            "full_name_en",
            "employee_details__name_th",
            "employee_number",
            "new_passport_number",
            "passport_number",
            "employer__name_en",
        ],
    )

    if employer_id:
        employees = employees.filter(employer_id=employer_id)

    today = datetime.now().date()
    if rp_status == "expired":
        employees = employees.filter(new_passport_expiry_date__lt=today)
    elif rp_status == "expiring_soon":
        employees = employees.filter(
            new_passport_expiry_date__gte=today,
            new_passport_expiry_date__lte=today + timedelta(days=90),
        )
    elif rp_status == "valid":
        employees = employees.filter(new_passport_expiry_date__gt=today + timedelta(days=90))
    elif rp_status == "none":
        employees = employees.filter(
            models.Q(new_passport_number__isnull=True) | models.Q(new_passport_number="")
        )

    employees = employees.order_by("-created_at")

    def fmt_date(value):
        return value.strftime("%d %b %Y") if value else ""

    def rp_label(employee):
        if not employee.new_passport_number:
            return "Missing"
        return {
            "expired": "Expired",
            "expiring_soon": "Expiring soon",
            "valid": "Valid",
        }.get(employee.new_passport_status, "-")

    columns = [
        "No", "Employee", "Employee No", "Employer", "Old Passport Expiry",
        "New Passport No.", "New Passport Expiry", "Status",
    ]

    rows = [
        [
            idx,
            (
                f"{e.profile.prefix_en or ''} {e.full_name_en}".strip()
                if e.profile
                else e.full_name_en
            ),
            e.employee_number or "",
            e.employer.name_en if e.employer else "",
            fmt_date(e.passport_expiry_date),
            e.new_passport_number or "",
            fmt_date(e.new_passport_expiry_date),
            rp_label(e),
        ]
        for idx, e in enumerate(employees, start=1)
    ]

    filename = f"red_passport_{datetime.now().strftime('%b-%d-%Y')}.xlsx"
    return export_to_excel(filename, columns, rows)


@custom_login_required("dashboard_login")
@role_permission_required("view_employeemodel")
def red_passport_history(request, pk):
    employee = get_object_or_404(EmployeeModel, id=pk)
    records = employee.red_passport_records.select_related("created_by").order_by("-exchange_date")
    context = {
        "employee": employee,
        "records": records,
    }
    return render(request, "dashboard/red_passport_history.html", context)


# ========================
# MOU List & Bulk Enroll
# ========================
def _mou_workflow_type():
    """MOU Import workflow type ကို ရယူသည် (default types များရှိပြီးသား ဖြစ်စေရန်)."""
    from views.dashboard.workflow_job_views import ensure_default_workflow_types

    ensure_default_workflow_types()
    return WorkflowTypeModel.objects.filter(code="mou_import", is_deleted=False).first()


@custom_login_required("dashboard_login")
@role_permission_required("view_employeemodel")
def mou_list(request):
    mou_type = _mou_workflow_type()

    employees = (
        EmployeeModel.objects.filter(is_deleted=False)
        .select_related("employer", "employee_details", "employee_details__nationality")
    )

    search = request.GET.get("search", "")
    mou_status = request.GET.get("mou_status", "none")   # none/has/"" (all)
    employer_id = request.GET.get("employer", "")
    if employer_id:
        try:
            employer_id = UUID(employer_id)
        except ValueError:
            messages.error(request, "Select a valid employer.")
            employer_id = ""

    if search:
        employees = employees.filter(
            models.Q(full_name_en__icontains=search)
            | models.Q(employee_details__name_th__icontains=search)
            | models.Q(employee_number__icontains=search)
            | models.Q(passport_number__icontains=search)
            | models.Q(employer__name_en__icontains=search)
        )
    if employer_id:
        employees = employees.filter(employer_id=employer_id)

    if mou_type:
        mou_workflows = EmployeeWorkflowModel.objects.filter(
            employee=models.OuterRef("pk"),
            workflow_type=mou_type,
            is_deleted=False,
        )
        employees = employees.annotate(has_mou=models.Exists(mou_workflows))
    else:
        employees = employees.annotate(
            has_mou=models.Value(False, output_field=models.BooleanField())
        )

    if mou_status == "has":
        employees = employees.filter(has_mou=True)
    elif mou_status == "none":
        employees = employees.filter(has_mou=False)

    employees = employees.order_by("-created_at")

    per_page = int(request.GET.get("per_page", 25))
    paginator = Paginator(employees, per_page)
    page_obj = paginator.get_page(request.GET.get("page", 1))

    current = page_obj.number
    total_pages = paginator.num_pages
    if total_pages <= 5:
        page_range = range(1, total_pages + 1)
    elif current <= 3:
        page_range = [1, 2, 3, 4, "...", total_pages]
    elif current >= total_pages - 2:
        page_range = [1, "...", total_pages - 3, total_pages - 2, total_pages - 1, total_pages]
    else:
        page_range = [1, "...", current - 1, current, current + 1, "...", total_pages]

    query_params = request.GET.copy()
    query_params.pop("page", None)

    context = {
        "employees": page_obj,
        "page_obj": page_obj,
        "paginator": paginator,
        "page_range": page_range,
        "page_query": query_params.urlencode(),
        "total_count": paginator.count,
        "search": search,
        "mou_status": mou_status,
        "mou_type": mou_type,
        "employers": EmployerModel.objects.filter(is_deleted=False).order_by("name_en"),
        "querystring": request.GET.urlencode(),
    }
    return render(request, "dashboard/mou_list.html", context)


@custom_login_required("dashboard_login")
@role_permission_required("view_employeemodel")
def mou_export_excel(request):
    mou_type = _mou_workflow_type()

    search = request.GET.get("search", "")
    date = request.GET.get("date", "")
    date_range = request.GET.get("date_range", "")
    mou_status = request.GET.get("mou_status", "none")
    employer_id = request.GET.get("employer", "")
    if employer_id:
        try:
            employer_id = UUID(employer_id)
        except ValueError:
            employer_id = ""

    employees = filter_queryset_for_export(
        EmployeeModel.objects.filter(is_deleted=False).select_related(
            "employer", "employee_details", "employee_details__nationality"
        ),
        search=search,
        date=date,
        date_range=date_range,
        date_field="created_at",
        search_fields=[
            "full_name_en",
            "employee_details__name_th",
            "employee_number",
            "passport_number",
            "employer__name_en",
        ],
    )

    if employer_id:
        employees = employees.filter(employer_id=employer_id)

    if mou_type:
        mou_workflows = EmployeeWorkflowModel.objects.filter(
            employee=models.OuterRef("pk"),
            workflow_type=mou_type,
            is_deleted=False,
        )
        employees = employees.annotate(has_mou=models.Exists(mou_workflows))
    else:
        employees = employees.annotate(
            has_mou=models.Value(False, output_field=models.BooleanField())
        )

    if mou_status == "has":
        employees = employees.filter(has_mou=True)
    elif mou_status == "none":
        employees = employees.filter(has_mou=False)

    employees = employees.order_by("-created_at")

    columns = ["No", "Employee", "Employee No", "Employer", "Status"]

    rows = [
        [
            idx,
            (
                f"{e.profile.prefix_en or ''} {e.full_name_en}".strip()
                if e.profile
                else e.full_name_en
            ),
            e.employee_number or "",
            e.employer.name_en if e.employer else "",
            "MOU exists" if e.has_mou else "MOU missing",
        ]
        for idx, e in enumerate(employees, start=1)
    ]

    filename = f"mou_{datetime.now().strftime('%b-%d-%Y')}.xlsx"
    return export_to_excel(filename, columns, rows)


@custom_login_required("dashboard_login")
@role_permission_required("add_employeeworkflowmodel")
@require_POST
def mou_bulk_enroll(request):
    """MOU page ပေါ်မှာ ရွေးထားသော အလုပ်သမားများကို MOU Import workflow ထဲ bulk enroll ပြုလုပ်သည်."""
    mou_type = _mou_workflow_type()
    if not mou_type:
        messages.error(request, "MOU workflow type is not available.")
        return redirect("mou_list")

    employee_ids = request.POST.getlist("employee_ids")
    if not employee_ids:
        messages.error(request, "Choose at least one worker.")
        return redirect("mou_list")

    already_enrolled = EmployeeWorkflowModel.objects.filter(
        workflow_type=mou_type,
        is_deleted=False,
    ).values_list("employee_id", flat=True)

    eligible = EmployeeModel.objects.filter(
        id__in=employee_ids,
        is_deleted=False,
    ).exclude(id__in=already_enrolled)

    added = 0
    with transaction.atomic():
        for employee in eligible:
            _, created = EmployeeWorkflowModel.get_or_start(
                employee, mou_type, user=request.user,
            )
            if created:
                added += 1

    if added:
        messages.success(request, f"{added} worker(s) added to MOU.")
    else:
        messages.info(request, "No new worker was added to MOU.")

    next_query = request.POST.get("next", "")
    if next_query:
        return redirect(f"{reverse('mou_list')}?{next_query}")
    return redirect("mou_list")


# ========================
# Employee Create
# ========================
@custom_login_required("dashboard_login")
@role_permission_required("add_employeemodel")
@transaction.atomic
def employee_create(request):
    if request.method == "POST":
        account_input = _worker_account_input(request)
        if account_input is None:
            return redirect("employee_create")
        account_email, account_password = account_input

        employer = None
        employer_id = (request.POST.get("employer") or "").strip()
        if employer_id:
            employer = get_object_or_404(EmployerModel, id=employer_id)

        employee = EmployeeModel.objects.create(
            employer=employer,
            full_name_en=request.POST.get("full_name_en"),
            passport_number=request.POST.get("passport_number"),
            new_passport_number=request.POST.get("new_passport_number"),
            passport_expiry_date=request.POST.get("passport_expiry_date") or None,
            new_passport_expiry_date=request.POST.get("new_passport_expiry_date") or None,
            pink_card_number=request.POST.get("pink_card_number"),
            visa_issue_date=request.POST.get("visa_issue_date") or None,
            visa_expiry_date=request.POST.get("visa_expiry_date") or None,
            start_date=request.POST.get("start_date") or None,
            employee_number=request.POST.get("employee_number"),
            work_permit_number=request.POST.get("work_permit_number"),
            work_permit_issue_date=request.POST.get("work_permit_issue_date") or None,
            work_permit_expiry_date=request.POST.get("work_permit_expiry_date") or None,
            report_90day_date=request.POST.get("report_90day_date") or None,
            report_90day_start_date=request.POST.get("report_90day_start_date") or None,
            work_permit_type=request.POST.get("work_permit_type"),
            pakan_number=request.POST.get("pakan_number"),
            identification_number=request.POST.get("identification_number"),
            tax_id_number=request.POST.get("tax_id_number"),
            work_department=request.POST.get("work_department"),
            internal_note=request.POST.get("internal_note"),
            login_email=account_email,
            created_by=request.user,
        )

        _save_employee_profile(request, employee)
        _save_employee_home_address(request, employee)
        _save_worker_account(employee, account_email, account_password)

        messages.success(request, CREATE)
        return redirect("employee_list")

    context = {
        "employers": EmployerModel.objects.filter(is_deleted=False).order_by("name_en"),
        "nationalities": NationalityModel.objects.all().order_by("name"),
    }
    return render(request, "dashboard/employee_create.html", context)


# ========================
# Employee Update
# ========================
@custom_login_required("dashboard_login")
@role_permission_required("change_employeemodel")
@transaction.atomic
def employee_update(request, pk):
    employee = get_object_or_404(EmployeeModel, id=pk)

    if request.method == "POST":
        account_input = _worker_account_input(request, employee)
        if account_input is None:
            return redirect("employee_update", pk=employee.id)
        account_email, account_password = account_input

        if "employer" in request.POST:
            employee.employer_id = request.POST.get("employer") or None
        employee.full_name_en = request.POST.get("full_name_en")
        employee.passport_number = request.POST.get("passport_number")
        employee.new_passport_number = request.POST.get("new_passport_number")
        employee.passport_expiry_date = request.POST.get("passport_expiry_date") or None
        employee.new_passport_expiry_date = request.POST.get("new_passport_expiry_date") or None
        employee.pink_card_number = request.POST.get("pink_card_number")
        employee.visa_issue_date = request.POST.get("visa_issue_date") or None
        employee.visa_expiry_date = request.POST.get("visa_expiry_date") or None
        employee.start_date = request.POST.get("start_date") or None
        employee.employee_number = request.POST.get("employee_number")
        employee.work_permit_number = request.POST.get("work_permit_number")
        employee.work_permit_issue_date = request.POST.get("work_permit_issue_date") or None
        employee.work_permit_expiry_date = request.POST.get("work_permit_expiry_date") or None
        employee.report_90day_start_date = request.POST.get("report_90day_start_date") or None
        employee.work_permit_type = request.POST.get("work_permit_type")
        employee.pakan_number = request.POST.get("pakan_number")
        employee.identification_number = request.POST.get("identification_number")
        employee.tax_id_number = request.POST.get("tax_id_number")
        employee.work_department = request.POST.get("work_department")
        employee.internal_note = request.POST.get("internal_note")
        employee.login_email = account_email
        employee.status = request.POST.get("status", employee.status)

        employee.updated_by = request.user
        _save_employee_profile(request, employee)
        _record_90day_report(request, employee)
        _record_pakan_renewal(request, employee)
        _record_red_passport_exchange(request, employee)
        employee.save()
        _save_employee_home_address(request, employee)
        _save_worker_account(employee, account_email, account_password)
        messages.success(request, UPDATE)
        return redirect("employee_list")

    context = {
        "employee": employee,
        "home_address": employee.addresses.filter(address_type="home")
        .order_by("created_at")
        .first(),
        "employers": EmployerModel.objects.filter(is_deleted=False).order_by("name_en"),
        "nationalities": NationalityModel.objects.all().order_by("name"),
        "report_90day_records": employee.report_90day_records.order_by("-report_date"),
        "pakan_records": employee.pakan_records.select_related("created_by").order_by("-renew_date"),
        "red_passport_records": employee.red_passport_records.select_related("created_by").order_by("-exchange_date"),
    }
    return render(request, "dashboard/employee_update.html", context)


# ========================
# Employee Detail
# ========================
@custom_login_required("dashboard_login")
@role_permission_required("view_employeemodel")
def employee_detail(request, pk):
    employee = get_object_or_404(EmployeeModel, id=pk)
    context = {
        "employee": employee,
        "addresses": employee.addresses.all(),
        "documents": employee.documents.all(),
    }
    return render(request, "dashboard/employee_detail.html", context)


# ========================
# Employee Employment History (sidebar)
# ========================
@custom_login_required("dashboard_login")
@role_permission_required("view_employeemodel")
def employee_employment_history(request, pk):
    employee = get_object_or_404(EmployeeModel, id=pk)
    history = employee.employment_history.order_by("-effective_date")
    return render(
        request,
        "dashboard/employee_employment_history.html",
        {"employee": employee, "history": history},
    )


# ========================
# Employee Delete
# ========================
@custom_login_required("dashboard_login")
@role_permission_required("delete_employeemodel")
def employee_delete(request, pk):
    employee = get_object_or_404(EmployeeModel, id=pk)
    if request.method == "POST":
        if employee.profile and employee.profile.photo:
            employee.profile.photo.delete(save=False)

        employee.soft_delete(user=request.user)
        messages.success(request, DELETE)

        next_query = request.POST.get("next", "").lstrip("?")
        if next_query:
            return redirect(f"{reverse('employee_list')}?{next_query}")
        return redirect("employee_list")


# ========================
# Employee Export PDF / Excel
# ========================
@custom_login_required("dashboard_login")
@role_permission_required("view_employeemodel")
def employee_export_pdf(request):
    search = request.GET.get("search", "")
    date = request.GET.get("date", "")
    date_range = request.GET.get("date_range", "")

    employees = filter_queryset_for_export(
        EmployeeModel.objects.select_related("employer"),
        search=search,
        date=date,
        date_range=date_range,
        search_fields=["full_name_en", "passport_number"],
        date_field="created_at",
    )

    rows = [
        [
            idx,
            e.full_name_en,
            e.employer.name_en if e.employer else "",
            e.passport_number or "",
            e.work_permit_number or "",
            e.get_status_display(),
        ]
        for idx, e in enumerate(employees, start=1)
    ]

    filename = f"employee_{datetime.now().strftime('%b-%d-%Y')}.pdf"
    return export_to_pdf(
        filename,
        ["No", "Name", "Employer", "Passport No.", "Work Permit No.", "Status"],
        rows,
    )


def _employee_export_date(value):
    return value.strftime("%d %b %Y") if value else ""


# Employee Excel export အတွက် selectable columns — (key, header, extractor(e, idx))
EMPLOYEE_EXPORT_COLUMNS = [
    ("no", "No", lambda e, i: i),
    ("employee_number", "Employee No", lambda e, i: e.employee_number or ""),
    ("prefix", "Prefix", lambda e, i: e.profile.prefix_en or ""),
    ("name_en", "Name (EN)", lambda e, i: e.full_name_en or ""),
    ("name_suffix", "Name Suffix", lambda e, i: e.profile.name_suffix_en or ""),
    ("name_th", "Name (TH)", lambda e, i: f"{e.profile.title_th or ''} {e.profile.name_th or ''}".strip()),
    ("gender", "Gender", lambda e, i: e.profile.get_gender_display() or ""),
    ("date_of_birth", "Date of Birth", lambda e, i: _employee_export_date(e.profile.date_of_birth)),
    ("age", "Age", lambda e, i: e.age if e.age is not None else ""),
    ("height_cm", "Height (cm)", lambda e, i: float(e.profile.height_cm) if e.profile.height_cm is not None else ""),
    ("weight_kg", "Weight (kg)", lambda e, i: float(e.profile.weight_kg) if e.profile.weight_kg is not None else ""),
    ("father_name", "Father Name", lambda e, i: e.profile.father_name or ""),
    ("mother_name", "Mother Name", lambda e, i: e.profile.mother_name or ""),
    ("nationality", "Nationality", lambda e, i: e.profile.nationality.name if e.profile.nationality else ""),
    ("phone", "Phone", lambda e, i: e.profile.phone or ""),
    ("employer", "Employer", lambda e, i: e.employer.name_en if e.employer else ""),
    ("group", "Group", lambda e, i: e.team.group.name if e.team else ""),
    ("team", "Team", lambda e, i: e.team.name if e.team else ""),
    ("job_position", "Job Position", lambda e, i: e.profile.job_position or ""),
    ("job_description", "Job Description", lambda e, i: e.profile.job_description or ""),
    ("work_department", "Work Department", lambda e, i: e.work_department or ""),
    ("start_date", "Start Date", lambda e, i: _employee_export_date(e.start_date)),
    ("passport_number", "Passport No.", lambda e, i: e.passport_number or ""),
    ("new_passport_number", "New Passport No.", lambda e, i: e.new_passport_number or ""),
    ("passport_issue_place", "Passport Issue Place", lambda e, i: e.profile.passport_issue_place or ""),
    ("passport_issue_date", "Passport Issue Date", lambda e, i: _employee_export_date(e.profile.passport_issue_date)),
    ("passport_expiry_date", "Passport Expiry Date", lambda e, i: _employee_export_date(e.passport_expiry_date)),
    ("new_passport_expiry_date", "New Passport Expiry Date", lambda e, i: _employee_export_date(e.new_passport_expiry_date)),
    ("pink_card", "Pink Card", lambda e, i: e.pink_card_number or ""),
    ("visa_type", "Visa Type", lambda e, i: e.profile.visa_type or ""),
    ("visa_number", "Visa No.", lambda e, i: e.profile.visa_number or ""),
    ("visa_issue_place", "Visa Issue Place", lambda e, i: e.profile.visa_issue_place or ""),
    ("visa_issue_date", "Visa Issue Date", lambda e, i: _employee_export_date(e.visa_issue_date)),
    ("visa_expiry_date", "Visa Expiry Date", lambda e, i: _employee_export_date(e.visa_expiry_date)),
    ("visa_stamp_date", "Visa Stamp Date", lambda e, i: _employee_export_date(e.profile.visa_stamp_date)),
    ("work_permit_number", "Work Permit No.", lambda e, i: e.work_permit_number or ""),
    ("work_permit_type", "Work Permit Type", lambda e, i: e.work_permit_type or ""),
    ("work_permit_issue_date", "Work Permit Issue Date", lambda e, i: _employee_export_date(e.work_permit_issue_date)),
    ("work_permit_expiry_date", "Work Permit Expiry Date", lambda e, i: _employee_export_date(e.work_permit_expiry_date)),
    ("report_90day_date", "90-Day Report Date", lambda e, i: _employee_export_date(e.report_90day_date)),
    ("report_90day_start_date", "90-Day Start Date", lambda e, i: _employee_export_date(e.report_90day_start_date)),
    ("ra_number", "RA No.", lambda e, i: e.profile.ra_number or ""),
    ("pakan_number", "Pakan No.", lambda e, i: e.pakan_number or ""),
    ("application_number", "Application No.", lambda e, i: e.profile.application_number or ""),
    ("identification_number", "Identification No.", lambda e, i: e.identification_number or ""),
    ("tax_id_number", "Tax ID No.", lambda e, i: e.tax_id_number or ""),
    ("worker_employer_code", "Worker Employer Code", lambda e, i: e.profile.worker_employer_code or ""),
    ("worker_reference_number", "Worker Reference No.", lambda e, i: e.profile.worker_reference_number or ""),
    ("bank_name", "Bank Name", lambda e, i: e.profile.bank_name or ""),
    ("bank_account_number", "Bank Account No.", lambda e, i: e.profile.bank_account_number or ""),
    ("insurance_type", "Insurance Type", lambda e, i: e.employer.insurance_type if e.employer else ""),
    ("hospital_name", "Hospital Name", lambda e, i: e.employer.social_security_hospital if e.employer else ""),
    ("hospital_location", "Hospital Location", lambda e, i: e.employer.hospital_location if e.employer else ""),
    ("login_email", "Login Email", lambda e, i: e.login_email or ""),
    ("internal_note", "Internal Note", lambda e, i: e.internal_note or ""),
    ("status", "Status", lambda e, i: e.get_status_display() or ""),
]


@custom_login_required("dashboard_login")
@role_permission_required("view_employeemodel")
def employee_export_excel(request):
    search = request.GET.get("search", "")
    date = request.GET.get("date", "")
    date_range = request.GET.get("date_range", "")

    employees = filter_queryset_for_export(
        EmployeeModel.objects.select_related(
            "employer", "employee_details", "employee_details__nationality", "team__group"
        ),
        search=search,
        date=date,
        date_range=date_range,
        search_fields=["full_name_en", "employee_number", "passport_number"],
        date_field="created_at",
    )

    selected_keys = request.GET.getlist("columns")
    if selected_keys:
        selected = [col for col in EMPLOYEE_EXPORT_COLUMNS if col[0] in selected_keys]
    else:
        selected = EMPLOYEE_EXPORT_COLUMNS

    columns = [col[1] for col in selected]
    rows = [
        [extractor(e, idx) for _, _, extractor in selected]
        for idx, e in enumerate(employees, start=1)
    ]

    filename = f"employee_{datetime.now().strftime('%b-%d-%Y')}.xlsx"
    return export_to_excel(filename, columns, rows)


# ========================
# Employee Import (Excel)
# ========================
@custom_login_required("dashboard_login")
@role_permission_required("add_employeemodel")
def employee_import(request):
    if request.method != "POST":
        return redirect("employee_list")

    upload = request.FILES.get("file")
    if not upload:
        messages.error(request, "Excel ဖိုင် ရွေးပေးပါ။")
        return redirect("employee_list")
    if not upload.name.lower().endswith((".xlsx", ".xlsm")):
        messages.error(request, "Excel ဖိုင် (.xlsx) ပဲ တင်လို့ရပါတယ်။")
        return redirect("employee_list")

    employer = None
    employer_id = request.POST.get("employer", "").strip()
    if employer_id:
        employer = EmployerModel.objects.filter(
            id=employer_id, is_deleted=False
        ).first()
        if employer is None:
            messages.error(request, "ရွေးထားတဲ့ အလုပ်ရှင် မတွေ့ပါ။")
            return redirect("employee_list")

    with_accounts = request.POST.get("create_accounts") == "on"

    try:
        rows, meta = read_employee_rows(upload)
    except Exception as error:  # noqa: BLE001 - ဖိုင်ဖတ်လို့မရရင် အသိပေးရန်
        messages.error(request, f"Excel ဖိုင် ဖတ်လို့မရပါ: {error}")
        return redirect("employee_list")

    if meta.get("error"):
        messages.error(request, meta["error"])
        return redirect("employee_list")
    if not rows:
        messages.error(request, "Excel ထဲမှာ အလုပ်သမား data မတွေ့ပါ။")
        return redirect("employee_list")

    created, skipped, errors = import_employees(
        rows, employer=employer, created_by=request.user, with_accounts=with_accounts
    )

    request.session["employee_import_created"] = created
    context = {
        "created": created,
        "skipped": skipped,
        "errors": errors,
        "total_rows": len(rows),
        "employer": employer,
        "with_accounts": with_accounts,
        "header_row": meta.get("header_row"),
    }
    return render(request, "dashboard/employee_import_result.html", context)


@custom_login_required("dashboard_login")
@role_permission_required("view_employeemodel")
def employee_import_credentials(request):
    created = request.session.get("employee_import_created") or []
    rows = [
        (
            item["employee_number"],
            item["name"],
            item["passport_number"],
            item["login_email"],
            item["password"],
        )
        for item in created
    ]
    filename = f"employee_logins_{datetime.now().strftime('%b-%d-%Y-%H%M')}.xlsx"
    return export_to_excel(
        filename,
        ["Emp. No.", "Name", "Passport No.", "Login email", "Password"],
        rows,
    )