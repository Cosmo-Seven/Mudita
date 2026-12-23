from django.shortcuts import render, get_object_or_404, redirect
from django.contrib import messages
from django.urls import reverse
from django.db import models
from django.db.models import Count, Q
from django import forms
from datetime import date
from uuid import UUID

from django.db import transaction
from django.utils.text import slugify

from utils.decorators import custom_login_required
from decorators.role_decorator import role_permission_required
from core.models import (
    EmployeeModel, EmployeeProfileModel, EmployerModel, NationalityModel, WorkflowTypeModel,
    WorkflowStageModel, WorkflowJobModel, EmployeeWorkflowModel,
    EmployeeWorkflowStageLogModel,
)

from django.http import HttpResponse, HttpResponseForbidden, JsonResponse, HttpResponseBadRequest
from django.views.decorators.http import require_POST
from views.dashboard.workflow_job_views import ensure_default_workflow_types


class WorkflowEmployeeCreateForm(forms.ModelForm):
    title_th = forms.CharField(required=False)
    name_th = forms.CharField(required=False)
    prefix_en = forms.CharField(required=False)
    name_suffix_en = forms.CharField(required=False)
    photo = forms.ImageField(required=False)
    height_cm = forms.DecimalField(required=False, max_digits=5, decimal_places=1)
    weight_kg = forms.DecimalField(required=False, max_digits=5, decimal_places=1)
    father_name = forms.CharField(required=False)
    mother_name = forms.CharField(required=False)
    gender = forms.ChoiceField(required=False, choices=(("", ""),) + EmployeeProfileModel.GENDER_CHOICES)
    date_of_birth = forms.DateField(required=False)
    phone = forms.CharField(required=False)
    nationality = forms.ModelChoiceField(queryset=NationalityModel.objects.none(), required=False)
    passport_issue_place = forms.CharField(required=False)
    passport_issue_date = forms.DateField(required=False)
    visa_type = forms.CharField(required=False)
    visa_issue_place = forms.CharField(required=False)
    visa_stamp_date = forms.DateField(required=False)
    visa_number = forms.CharField(required=False)
    job_position = forms.CharField(required=False)
    job_description = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 2}))
    ra_number = forms.CharField(required=False)
    application_number = forms.CharField(required=False)
    worker_employer_code = forms.CharField(required=False)
    worker_reference_number = forms.CharField(required=False)
    bank_name = forms.CharField(required=False)
    bank_account_number = forms.CharField(required=False)
    insurance_type = forms.CharField(required=False)
    diagnosed_hospital = forms.CharField(required=False)

    class Meta:
        model = EmployeeModel
        fields = [
            "employer",
            "full_name_en",
            "passport_number",
            "new_passport_number",
            "passport_expiry_date",
            "new_passport_expiry_date",
            "visa_issue_date",
            "visa_expiry_date",
            "pink_card_number",
            "start_date",
            "employee_number",
            "work_permit_number",
            "work_permit_issue_date",
            "work_permit_expiry_date",
            "report_90day_date",
            "report_90day_start_date",
            "work_permit_type",
            "pakan_number",
            "identification_number",
            "tax_id_number",
            "work_department",
            "internal_note",
            "login_email",
        ]
        widgets = {
            "employer": forms.Select(),
            "date_of_birth": forms.DateInput(attrs={"type": "date"}),
            "passport_issue_date": forms.DateInput(attrs={"type": "date"}),
            "passport_expiry_date": forms.DateInput(attrs={"type": "date"}),
            "visa_expiry_date": forms.DateInput(attrs={"type": "date"}),
            "visa_stamp_date": forms.DateInput(attrs={"type": "date"}),
            "start_date": forms.DateInput(attrs={"type": "date"}),
            "work_permit_issue_date": forms.DateInput(attrs={"type": "date"}),
            "work_permit_expiry_date": forms.DateInput(attrs={"type": "date"}),
            "report_90day_date": forms.DateInput(attrs={"type": "date"}),
            "job_description": forms.Textarea(attrs={"rows": 2}),
            "height_cm": forms.NumberInput(attrs={"step": "0.1", "min": "0"}),
            "weight_kg": forms.NumberInput(attrs={"step": "0.1", "min": "0"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["employer"].queryset = EmployerModel.objects.filter(
            is_deleted=False
        ).order_by("name_en")
        self.fields["nationality"].queryset = NationalityModel.objects.all().order_by("name")
        for field in self.fields.values():
            css_class = "form-select" if isinstance(field.widget, forms.Select) else "form-control"
            field.widget.attrs["class"] = css_class
        for field_name in (
            "date_of_birth", "passport_issue_date", "visa_stamp_date",
        ):
            self.fields[field_name].widget = forms.DateInput(attrs={"type": "date", "class": "form-control"})
        self.fields["photo"].widget.attrs.update({"accept": ".jpg,.jpeg,.png"})
        self.fields["nationality"].widget.attrs["class"] = "form-select"
        self.fields["employer"].label = "Employer"
        self.fields["full_name_en"].label = "Full name (English)"
        self.fields["login_email"].label = "Email"
        for field_name, field in self.fields.items():
            if field.required:
                field.label = f"{field.label} *"


def _add_employee_modal_context(request, workflow_type, employer_id, search, workflow_job_id=""):
    workflow_job = WorkflowJobModel.objects.filter(
        pk=workflow_job_id,
        workflow_type=workflow_type,
        is_deleted=False,
    ).select_related("employer").first() if workflow_job_id else None
    if workflow_job:
        employer_id = str(workflow_job.employer_id)

    already_enrolled_ids = EmployeeWorkflowModel.objects.filter(
        workflow_type=workflow_type,
        is_deleted=False,
    ).values_list("employee_id", flat=True)

    employees = EmployeeModel.objects.filter(
        is_deleted=False,
    ).exclude(id__in=already_enrolled_ids).select_related(
        "employer", "employee_details", "employee_details__nationality"
    )
    is_employer_change = workflow_type.code == "employer_entry_change"
    if employer_id and not is_employer_change:
        employees = employees.filter(employer_id=employer_id)
    if search:
        employees = employees.filter(
            Q(full_name_en__icontains=search) | Q(employer__name_en__icontains=search)
        )
    employees = employees.order_by("full_name_en")[:100]  # keep the modal light

    return {
        "workflow_type": workflow_type,
        "employees": employees,
        "employer_options": EmployerModel.objects.filter(is_deleted=False).order_by("name_en"),
        "selected_employer_id": employer_id,
        "workflow_job": workflow_job,
        "workflow_job_id": str(workflow_job.id) if workflow_job else "",
        "search": search,
        "can_create_employee": request.user.has_permission("add_employeemodel"),
        "manual_form": WorkflowEmployeeCreateForm(initial={"employer": employer_id}),
        "active_tab": "existing",
        "is_employer_change": is_employer_change,
    }


@custom_login_required("dashboard_login")
@role_permission_required("add_employeeworkflowmodel")
def workflow_add_employee_modal(request, workflow_type_code):
    """Opens the 'Add Employee' modal — lists employees not yet enrolled in this
    workflow type, optionally pre-filtered by employer (when opened from an
    employer row's own +Add button) and/or a live search box."""
    workflow_type = get_object_or_404(WorkflowTypeModel, code=workflow_type_code)
    employer_id = request.GET.get("employer_id", "")
    workflow_job_id = request.GET.get("workflow_job_id", "")
    search = request.GET.get("search", "").strip()

    context = _add_employee_modal_context(
        request, workflow_type, employer_id, search, workflow_job_id
    )
    return render(request, "dashboard/components/workflow_add_employee_modal_content.html", context)


@custom_login_required("dashboard_login")
@role_permission_required("add_employeeworkflowmodel")
@require_POST
def workflow_add_employee(request, workflow_type_code):
    """Submits the checked employees from the modal — enrolls each one into
    this workflow type (creates EmployeeWorkflowModel rows) and re-renders the
    same modal with an updated (now-shorter) list, plus an HX-Trigger so the
    page behind it can refresh the employer counts/rows without a full reload."""
    workflow_type = get_object_or_404(WorkflowTypeModel, code=workflow_type_code)
    mode = request.POST.get("mode", "existing")
    employee_ids = request.POST.getlist("employee_ids")
    employer_id = request.POST.get("employer_id", "")
    workflow_job_id = request.POST.get("workflow_job_id", "")
    search = request.POST.get("search", "").strip()
    workflow_job = WorkflowJobModel.objects.filter(
        pk=workflow_job_id,
        workflow_type=workflow_type,
        is_deleted=False,
    ).select_related("employer").first() if workflow_job_id else None

    if mode == "manual":
        if not request.user.has_permission("add_employeemodel"):
            return HttpResponseForbidden("You do not have permission to create employees.")

        form = WorkflowEmployeeCreateForm(request.POST, request.FILES)
        if form.is_valid():
            employee_employer_id = form.cleaned_data["employer"].id
            if workflow_job_id and (
                not workflow_job or workflow_job.employer_id != employee_employer_id
            ):
                context = _add_employee_modal_context(
                    request, workflow_type, str(employee_employer_id), search, workflow_job_id
                )
                context.update({
                    "active_tab": "manual",
                    "manual_form": form,
                    "selection_error": "Choose a work set for the selected employer.",
                })
                return render(request, "dashboard/components/workflow_add_employee_modal_content.html", context)

            with transaction.atomic():
                employee = form.save(commit=False)
                employee.created_by = request.user
                employee.save()
                profile_values = {
                    field_name: form.cleaned_data.get(field_name)
                    for field_name in (
                        "title_th", "name_th", "prefix_en", "name_suffix_en", "photo",
                        "height_cm", "weight_kg", "father_name", "mother_name", "gender",
                        "date_of_birth", "phone", "nationality", "passport_issue_place",
                        "passport_issue_date", "visa_type", "visa_issue_place",
                        "visa_stamp_date", "visa_number", "job_position", "job_description",
                        "ra_number", "application_number", "worker_employer_code",
                        "worker_reference_number", "bank_name", "bank_account_number",
                        "insurance_type", "diagnosed_hospital",
                    )
                }
                profile_values["nationality_id"] = profile_values.pop("nationality").id if profile_values["nationality"] else None
                EmployeeProfileModel.objects.update_or_create(
                    employee=employee,
                    defaults=profile_values,
                )
                EmployeeWorkflowModel.get_or_start(
                    employee,
                    workflow_type,
                    user=request.user,
                    workflow_job=workflow_job,
                )

            employer_id = str(employee.employer_id)
            context = _add_employee_modal_context(
                request, workflow_type, employer_id, "", workflow_job_id
            )
            context.update({
                "active_tab": "manual",
                "manual_form": WorkflowEmployeeCreateForm(initial={"employer": employer_id}),
                "created_employee": employee,
            })
            response = render(request, "dashboard/components/workflow_add_employee_modal_content.html", context)
            response["HX-Trigger"] = "workflowEmployeesAdded"
            return response

        employer_id = request.POST.get("employer", "")
        context = _add_employee_modal_context(
            request, workflow_type, employer_id, search, workflow_job_id
        )
        context.update({
            "active_tab": "manual",
            "manual_form": form,
        })
        return render(request, "dashboard/components/workflow_add_employee_modal_content.html", context)

    is_employer_change = workflow_type.code == "employer_entry_change"
    target_employer = None
    if is_employer_change:
        target_employer = EmployerModel.objects.filter(
            id=employer_id, is_deleted=False
        ).first()
        if not target_employer:
            context = _add_employee_modal_context(request, workflow_type, employer_id, search)
            context["selection_error"] = "Choose the new employer before adding employees."
            return render(request, "dashboard/components/workflow_add_employee_modal_content.html", context)

    selected_employer_id = target_employer.id if target_employer else employer_id
    if workflow_job_id and (
        not workflow_job or str(workflow_job.employer_id) != str(selected_employer_id)
    ):
        context = _add_employee_modal_context(
            request, workflow_type, employer_id, search, workflow_job_id
        )
        context["selection_error"] = "Choose a work set for the selected employer."
        return render(request, "dashboard/components/workflow_add_employee_modal_content.html", context)

    unique_employee_ids = set(employee_ids)
    if not unique_employee_ids:
        context = _add_employee_modal_context(
            request, workflow_type, employer_id, search, workflow_job_id
        )
        context["selection_error"] = "Choose at least one employee."
        return render(request, "dashboard/components/workflow_add_employee_modal_content.html", context)

    eligible_employees = EmployeeModel.objects.filter(
        id__in=employee_ids,
        is_deleted=False,
    ).exclude(
        id__in=EmployeeWorkflowModel.objects.filter(
            workflow_type=workflow_type,
            is_deleted=False,
        ).values_list("employee_id", flat=True)
    )
    if not is_employer_change and employer_id:
        eligible_employees = eligible_employees.filter(employer_id=employer_id)

    eligible_employee_ids = {
        str(employee_id) for employee_id in eligible_employees.values_list("id", flat=True)
    }
    if eligible_employee_ids != unique_employee_ids:
        context = _add_employee_modal_context(
            request, workflow_type, employer_id, search, workflow_job_id
        )
        context["selection_error"] = "Some selected employees are unavailable or already added."
        return render(request, "dashboard/components/workflow_add_employee_modal_content.html", context)

    added = 0
    with transaction.atomic():
        for employee in eligible_employees.select_related("employer"):
            if target_employer:
                employee.employer = target_employer
                employee.updated_by = request.user
                employee.save(update_fields=["employer", "updated_by", "updated_at"])
            _, created = EmployeeWorkflowModel.get_or_start(
                employee,
                workflow_type,
                user=request.user,
                workflow_job=workflow_job,
            )
            if created:
                added += 1

    context = _add_employee_modal_context(
        request, workflow_type, employer_id, search, workflow_job_id
    )
    context["added_count"] = added
    response = render(request, "dashboard/components/workflow_add_employee_modal_content.html", context)
    if added:
        response["HX-Trigger"] = "workflowEmployeesAdded"
    return response


@custom_login_required("dashboard_login")
@role_permission_required("add_employeeworkflowmodel")
@require_POST
def employee_workflow_quick_enroll(request, employee_id, workflow_type_code):
    """Employee card/table ပေါ်က workflow action button ကနေ တစ်ယောက်ချင်းစီ
    workflow ထဲ ချက်ချင်း enroll ပြုလုပ်သည် (modal မဖွင့်ဘဲ)."""
    employee = get_object_or_404(EmployeeModel, id=employee_id, is_deleted=False)
    ensure_default_workflow_types()
    workflow_type = get_object_or_404(WorkflowTypeModel, code=workflow_type_code, is_deleted=False)

    _, created = EmployeeWorkflowModel.get_or_start(
        employee, workflow_type, user=request.user,
    )
    if created:
        messages.success(request, f"{employee.full_name_en} added to {workflow_type.name}.")
    else:
        messages.info(request, f"{employee.full_name_en} is already in {workflow_type.name}.")

    next_url = request.POST.get("next") or request.META.get("HTTP_REFERER") or reverse("employee_list")
    return redirect(next_url)


def _appointment_modal_context(initial_date="", values=None, errors=None):
    """Appointment ထည့်တဲ့ modal အတွက် context — workflow type, employee list
    နဲ့ ရွေးထားတဲ့ date ကို စုစည်းပေးသည်။"""
    values = values or {}
    if initial_date and "appointment_date" not in values:
        values["appointment_date"] = initial_date
    return {
        "workflow_types": WorkflowTypeModel.objects.filter(is_deleted=False).order_by("order", "name"),
        "employees": EmployeeModel.objects.filter(is_deleted=False).select_related("employer").order_by("full_name_en"),
        "values": values,
        "errors": errors or {},
    }


@custom_login_required("dashboard_login")
@role_permission_required("add_employeeworkflowmodel")
def workflow_appointment_modal(request):
    """ကယ်လင်ဒါ ရက် cell ကို နှိပ်တဲ့အခါ ဖွင့်တဲ့ 'Add Appointment' modal —
    workflow type, employee နဲ့ ရက်စွဲ ရွေးပြီး appointment သတ်မှတ်နိုင်သည်။
    ရက်စွဲကို ကယ်လင်ဒါက နှိပ်လိုက်တဲ့ ရက်နဲ့ pre-fill လုပ်ပေးသည်။"""
    ensure_default_workflow_types()
    initial_date = request.GET.get("date", "").strip()
    if initial_date:
        try:
            date.fromisoformat(initial_date)
        except ValueError:
            initial_date = ""
    context = _appointment_modal_context(
        initial_date=initial_date or date.today().isoformat()
    )
    return render(request, "dashboard/components/workflow_appointment_modal_content.html", context)


@custom_login_required("dashboard_login")
@role_permission_required("add_employeeworkflowmodel")
@require_POST
def workflow_appointment_save(request):
    """Modal က submit လုပ်တဲ့အခါ — ရွေးထားတဲ့ employee ကို အဲ့ workflow type
    ထဲ မရှိသေးရင် အလိုအလျောက် enroll (get_or_start) လုပ်ပြီး appointment_date
    ကို သတ်မှတ်သည်။ ပြီးရင် HX-Trigger နဲ့ နောက်ကွယ်က ကယ်လင်ဒါကို refresh
    လုပ်စေသည်။"""
    ensure_default_workflow_types()
    values = {
        "appointment_date": request.POST.get("appointment_date", "").strip(),
        "workflow_type_id": request.POST.get("workflow_type_id", "").strip(),
        "employee_id": request.POST.get("employee_id", "").strip(),
    }
    errors = {}

    appointment_date = None
    if values["appointment_date"]:
        try:
            appointment_date = date.fromisoformat(values["appointment_date"])
        except ValueError:
            errors["appointment_date"] = "Enter a valid date."
    else:
        errors["appointment_date"] = "Choose an appointment date."

    workflow_type = WorkflowTypeModel.objects.filter(
        id=values["workflow_type_id"], is_deleted=False
    ).first() if values["workflow_type_id"] else None
    if not workflow_type:
        errors["workflow_type_id"] = "Choose a work type."

    employee = EmployeeModel.objects.filter(
        id=values["employee_id"], is_deleted=False
    ).first() if values["employee_id"] else None
    if not employee:
        errors["employee_id"] = "Choose an employee."

    if errors:
        context = _appointment_modal_context(values=values, errors=errors)
        return render(request, "dashboard/components/workflow_appointment_modal_content.html", context)

    with transaction.atomic():
        workflow, _ = EmployeeWorkflowModel.get_or_start(
            employee, workflow_type, user=request.user
        )
        workflow.appointment_date = appointment_date
        workflow.updated_by = request.user
        workflow.save(update_fields=["appointment_date", "updated_by", "updated_at"])

    context = _appointment_modal_context(values=values)
    context.update({
        "saved": True,
        "saved_employee": employee,
        "saved_workflow_type": workflow_type,
        "saved_date": appointment_date,
    })
    response = render(request, "dashboard/components/workflow_appointment_modal_content.html", context)
    response["HX-Trigger"] = "workflowAppointmentSaved"
    return response


@custom_login_required("dashboard_login")
@role_permission_required("view_workflowtypemodel")
def workflow_appointments_day(request):
    """ကယ်လင်ဒါ ရက် cell ပေါ်ရှိ counter ကို နှိပ်တဲ့အခါ — အဲ့ရက်အတွင်း
    appointment ရှိတဲ့ employee တွေကို စာရင်းပြသည့် modal ကို render လုပ်သည်။
    Calendar counter နဲ့ တူညီအောင် cancelled record များကို ဖယ်ထားသည်။"""
    day_raw = request.GET.get("date", "").strip()
    try:
        day = date.fromisoformat(day_raw)
    except ValueError:
        day = date.today()

    search = request.GET.get("search", "").strip()

    appointments = (
        EmployeeWorkflowModel.objects.filter(
            workflow_type__is_deleted=False,
            is_deleted=False,
            appointment_date=day,
        )
        .exclude(status="cancelled")
        .select_related(
            "employee",
            "employee__employer",
            "employee__employee_details",
            "employee__employee_details__nationality",
            "workflow_type",
            "workflow_job",
        )
        .order_by("employee__full_name_en")
    )
    if search:
        appointments = appointments.filter(
            Q(employee__full_name_en__icontains=search)
            | Q(employee__employee_details__name_th__icontains=search)
            | Q(employee__identification_number__icontains=search)
            | Q(employee__passport_number__icontains=search)
            | Q(employee__employer__name_en__icontains=search)
            | Q(workflow_type__name__icontains=search)
            | Q(project_name__icontains=search)
        )

    context = {
        "day": day,
        "appointments": appointments,
        "appointment_count": appointments.count(),
        "search": search,
    }
    return render(request, "dashboard/components/workflow_appointments_modal_content.html", context)


@custom_login_required("dashboard_login")
@role_permission_required("view_employeeworkflowmodel")
def workflow_dashboard(request, workflow_type_code="employer_entry_change"):
    ensure_default_workflow_types()
    workflow_type = get_object_or_404(WorkflowTypeModel, code=workflow_type_code)
    stages = workflow_type.stages.order_by("order")

    sibling_types = WorkflowTypeModel.objects.filter(is_deleted=False).order_by("order", "name")

    workflows = EmployeeWorkflowModel.objects.filter(
        workflow_type=workflow_type,
        is_deleted=False,
    ).select_related(
        "employee", "employee__employer", "current_stage"
    )

    employer_id = request.GET.get("employer", "")
    search = request.GET.get("search", "")
    if search:
        workflows = workflows.filter(
            Q(employee__full_name_en__icontains=search) | Q(employee__employer__name_en__icontains=search)
        )
    if employer_id:
        workflows = workflows.filter(employee__employer_id=employer_id)
    workflow_jobs = WorkflowJobModel.objects.filter(
        workflow_type=workflow_type,
        is_deleted=False,
    )
    if search:
        workflow_jobs = workflow_jobs.filter(
            Q(employer__name_en__icontains=search)
            | Q(project_name__icontains=search)
        )
    if employer_id:
        workflow_jobs = workflow_jobs.filter(employer_id=employer_id)

    # ===== Top stat cards =====
    today = date.today()
    stat_cards = {
        "total_employees": EmployeeModel.objects.filter(status="active").count(),
        "daily_check": workflows.filter(updated_at__date=today).count(),
        "not_started": workflows.filter(current_stage__isnull=True).count(),
        "cancelled": workflows.filter(status="cancelled").count(),
        "completed": workflows.filter(status="finished").count(),
        "active_projects": workflows.filter(status="in_progress").values("employee__employer").distinct().count(),
    }

    stage_counts = {
        stage.id: workflows.filter(current_stage=stage).count() for stage in stages
    }

    # ===== Employer data for filters and grouped list =====
    employer_options = EmployerModel.objects.order_by("name_en")

    employers = list(
        EmployerModel.objects.filter(
            Q(employees__workflows__in=workflows)
            | Q(workflow_jobs__in=workflow_jobs)
        )
        .annotate(
            total_count=Count("employees__workflows", filter=Q(employees__workflows__workflow_type=workflow_type, employees__workflows__is_deleted=False), distinct=True),
            pending_count=Count("employees__workflows", filter=Q(employees__workflows__workflow_type=workflow_type, employees__workflows__is_deleted=False, employees__workflows__status="in_progress"), distinct=True),
            done_count=Count("employees__workflows", filter=Q(employees__workflows__workflow_type=workflow_type, employees__workflows__is_deleted=False, employees__workflows__status="finished"), distinct=True),
            cancel_count=Count("employees__workflows", filter=Q(employees__workflows__workflow_type=workflow_type, employees__workflows__is_deleted=False, employees__workflows__status="cancelled"), distinct=True),
        )
        .distinct()
        .order_by("name_en", "id")
    )

    unassigned_workflows = EmployeeWorkflowModel.objects.filter(
        workflow_type=workflow_type,
        is_deleted=False,
        employee__employer__isnull=True,
    )
    if search:
        unassigned_workflows = unassigned_workflows.filter(
            employee__full_name_en__icontains=search
        )
    if unassigned_workflows.exists():
        employers.append(
            {
                "id": "unassigned",
                "name_en": "Unassigned (no employer)",
                "employer_id_number": "",
                "is_unassigned": True,
                "total_count": unassigned_workflows.count(),
                "pending_count": unassigned_workflows.filter(status="in_progress").count(),
                "done_count": unassigned_workflows.filter(status="finished").count(),
                "cancel_count": unassigned_workflows.filter(status="cancelled").count(),
            }
        )

    context = {
        "workflow_type": workflow_type,
        "workflow_types": sibling_types,
        "show_tabs": sibling_types.count() > 1,
        "stages": stages,
        "stat_cards": stat_cards,
        "stage_counts": stage_counts,
        "employer_options": employer_options,
        "employers": employers,
        "search": search,
        "can_add_job": request.user.has_permission("add_employeeworkflowmodel"),
        "can_delete_workflows": request.user.has_permission("delete_employeeworkflowmodel"),
        "show_create_job_button": (
            workflow_type.code in {"mou_import", "social_security"}
            or slugify(workflow_type.name) == "social-security-submission"
        ),
    }
    template = (
        "dashboard/components/workflow_dashboard_content.html"
        if request.GET.get("_workflow_fragment") == "dashboard"
        else "dashboard/workflow_dashboard.html"
    )
    return render(request, template, context)


@custom_login_required("dashboard_login")
@role_permission_required("view_employeeworkflowmodel")
def workflow_employer_employees(request, employer_id, workflow_type_code):
    workflow_type = get_object_or_404(WorkflowTypeModel, code=workflow_type_code)
    stages = workflow_type.stages.order_by("order")

    is_unassigned = employer_id == "unassigned"
    if is_unassigned:
        employer = None
        workflows = EmployeeWorkflowModel.objects.filter(
            workflow_type=workflow_type,
            employee__employer__isnull=True,
            is_deleted=False,
        ).select_related(
            "employee",
            "employee__employee_details",
            "employee__employee_details__nationality",
            "current_stage",
        ).prefetch_related("stage_logs")
        workflow_jobs = WorkflowJobModel.objects.none()
    else:
        employer = get_object_or_404(EmployerModel, id=employer_id)
        workflows = EmployeeWorkflowModel.objects.filter(
            workflow_type=workflow_type,
            employee__employer=employer,
            is_deleted=False,
        ).select_related(
            "employee",
            "employee__employee_details",
            "employee__employee_details__nationality",
            "current_stage",
        ).prefetch_related("stage_logs")
        workflow_jobs = WorkflowJobModel.objects.filter(
            workflow_type=workflow_type,
            employer=employer,
            is_deleted=False,
        ).annotate(
            employee_count=Count(
                "workflows",
                filter=Q(workflows__is_deleted=False),
                distinct=True,
            )
        ).order_by("created_at")

    template_name = (
        "dashboard/components/workflow_employee_cards_preparation.html"
        if workflow_type.group == "pre_production"
        else "dashboard/components/workflow_employee_cards.html"
    )

    context = {
        "workflows": workflows,
        "workflow_jobs": workflow_jobs,
        "stages": stages,
        "employer": employer,
        "workflow_type": workflow_type,
        "can_delete_workflows": request.user.has_permission("delete_employeeworkflowmodel"),
    }
    return render(request, template_name, context)


@custom_login_required("dashboard_login")
@role_permission_required("delete_employeeworkflowmodel")
@require_POST
def workflow_records_delete(request, workflow_type_code):
    workflow_type = get_object_or_404(
        WorkflowTypeModel, code=workflow_type_code, is_deleted=False
    )
    submitted_ids = request.POST.getlist("workflow_ids")
    if not submitted_ids:
        return JsonResponse(
            {"success": False, "error": "Select at least one workflow record."},
            status=400,
        )

    try:
        workflow_ids = list(
            dict.fromkeys(UUID(workflow_id) for workflow_id in submitted_ids)
        )
    except (TypeError, ValueError):
        return JsonResponse(
            {"success": False, "error": "Invalid workflow record ID."},
            status=400,
        )

    workflows = list(
        EmployeeWorkflowModel.objects.filter(
            pk__in=workflow_ids,
            workflow_type=workflow_type,
            is_deleted=False,
        )
    )
    if len(workflows) != len(workflow_ids):
        return JsonResponse(
            {
                "success": False,
                "error": "One or more selected workflow records were not found.",
            },
            status=404,
        )

    with transaction.atomic():
        for workflow in workflows:
            workflow.soft_delete(request.user)

    return JsonResponse({"success": True, "deleted_count": len(workflows)})


@custom_login_required("dashboard_login")
@role_permission_required("delete_employeeworkflowmodel")
@require_POST
def employee_workflow_remove(request, workflow_type_code, employee_id):
    """Remove an employee from a workflow (e.g. added by mistake) by soft-deleting
    the enrollment record, then let HTMX delete the card via hx-swap='delete'."""
    workflow_type = get_object_or_404(WorkflowTypeModel, code=workflow_type_code)
    employee = get_object_or_404(EmployeeModel, id=employee_id)

    workflows = EmployeeWorkflowModel.objects.filter(
        workflow_type=workflow_type,
        employee=employee,
        is_deleted=False,
    )
    for workflow in workflows:
        workflow.soft_delete(request.user)

    response = HttpResponse(status=200)
    response["HX-Trigger"] = "workflowEmployeeRemoved"
    return response


def _employee_workflow_card_context(workflow, workflow_type, stages):
    """Re-fetches the workflow with every relation the card partial needs, so a
    single HTMX POST can swap just that one card in place (no page reload)."""
    workflow = (
        EmployeeWorkflowModel.objects
        .select_related(
            "employee",
            "employee__employee_details",
            "employee__employee_details__nationality",
            "employee__employer",
            "current_stage",
        )
        .prefetch_related("stage_logs")
        .get(pk=workflow.pk)
    )
    return {
        "wf": workflow,
        "stages": stages,
        "employer": workflow.employee.employer,
        "workflow_type": workflow_type,
    }


def _render_workflow_card(request, workflow, workflow_type, stages):
    """Re-render exactly one employee workflow card for HTMX in-place swaps,
    using the same layout (prep vs. standard) the card had on the page."""
    context = _employee_workflow_card_context(workflow, workflow_type, stages)
    if workflow_type.group == "pre_production":
        context["workflows"] = [context["wf"]]
        template_name = "dashboard/components/workflow_employee_cards_preparation.html"
    else:
        template_name = "dashboard/components/workflow_employee_card.html"
    return render(request, template_name, context)


@custom_login_required("dashboard_login")
@role_permission_required("change_employeeworkflowmodel")
@require_POST
def employee_workflow_stage_toggle(request, workflow_type_code, employee_id, stage_id):
    """Click on a stage chip (e.g. 'Pink Card Registration'): marks it done (and
    everything before it) or, if it's already done, undoes it. Employees are
    lazily enrolled into the workflow the first time a stage is touched."""
    workflow_type = get_object_or_404(WorkflowTypeModel, code=workflow_type_code)
    employee = get_object_or_404(EmployeeModel, id=employee_id)
    stage = get_object_or_404(WorkflowStageModel, id=stage_id, workflow_type=workflow_type)
    stages = list(workflow_type.stages.order_by("order"))

    workflow, _ = EmployeeWorkflowModel.get_or_start(employee, workflow_type, user=request.user)
    workflow.toggle_stage(stage, user=request.user)

    return _render_workflow_card(request, workflow, workflow_type, stages)


@custom_login_required("dashboard_login")
@role_permission_required("change_employeeworkflowmodel")
@require_POST
def employee_workflow_set_status(request, workflow_type_code, employee_id, status):
    """Finish / Cancel / Reopen buttons — sets the overall status directly,
    independent of individual stage chips."""
    valid_statuses = dict(EmployeeWorkflowModel.STATUS_CHOICES)
    if status not in valid_statuses:
        return HttpResponseBadRequest("Invalid status.")

    workflow_type = get_object_or_404(WorkflowTypeModel, code=workflow_type_code)
    employee = get_object_or_404(EmployeeModel, id=employee_id)
    stages = list(workflow_type.stages.order_by("order"))

    workflow, _ = EmployeeWorkflowModel.get_or_start(employee, workflow_type, user=request.user)

    workflow.status = status
    workflow.updated_by = request.user
    if status == "finished" and stages:
        workflow.current_stage = stages[-1]
        for s in stages:
            EmployeeWorkflowStageLogModel.objects.get_or_create(workflow=workflow, stage=s)
    workflow.save()

    return _render_workflow_card(request, workflow, workflow_type, stages)


@custom_login_required("dashboard_login")
@role_permission_required("view_workflowstagemodel")
def workflow_steps_modal(request, workflow_type_code):
    workflow_type = get_object_or_404(WorkflowTypeModel, code=workflow_type_code)
    stages = workflow_type.stages.order_by("order")
    context = {"workflow_type": workflow_type, "stages": stages}
    return render(request, "dashboard/components/workflow_steps_modal_content.html", context)


def _render_workflow_steps_modal(request, workflow_type, error_message=None):
    context = {"workflow_type": workflow_type, "stages": workflow_type.stages.order_by("order"), "error_message": error_message}
    return render(request, "dashboard/components/workflow_steps_modal_content.html", context)


@custom_login_required("dashboard_login")
@role_permission_required("add_workflowstagemodel")
@require_POST
def workflow_stage_create(request, workflow_type_code):
    workflow_type = get_object_or_404(WorkflowTypeModel, code=workflow_type_code)
    name = request.POST.get("name", "").strip()

    if not name:
        if request.headers.get("HX-Request"):
            return _render_workflow_steps_modal(request, workflow_type, "Step name is required.")
        return JsonResponse({"success": False, "error": "Step name is required."})

    last_order = workflow_type.stages.aggregate(models.Max("order"))["order__max"] or 0
    stage = WorkflowStageModel.objects.create(
        workflow_type=workflow_type, name=name, order=last_order + 1, created_by=request.user
    )
    if request.headers.get("HX-Request"):
        return _render_workflow_steps_modal(request, workflow_type)
    return JsonResponse({"success": True, "id": str(stage.id), "name": stage.name, "order": stage.order})


@custom_login_required("dashboard_login")
@role_permission_required("change_workflowstagemodel")
@require_POST
def workflow_stage_update(request, pk):
    stage = get_object_or_404(WorkflowStageModel, id=pk)
    name = request.POST.get("name", "").strip()

    if not name:
        if request.headers.get("HX-Request"):
            return _render_workflow_steps_modal(request, stage.workflow_type, "Step name is required.")
        return JsonResponse({"success": False, "error": "Step name is required."})

    stage.name = name
    stage.updated_by = request.user
    stage.save()
    if request.headers.get("HX-Request"):
        return _render_workflow_steps_modal(request, stage.workflow_type)
    return JsonResponse({"success": True, "name": stage.name})


@custom_login_required("dashboard_login")
@require_POST
def workflow_stage_delete(request, pk):
    if not request.user.has_permission("delete_workflowstagemodel"):
        return HttpResponseForbidden("You do not have permission to delete workflow steps.")

    stage = get_object_or_404(WorkflowStageModel, id=pk)

    stage_is_in_use = (
        EmployeeWorkflowModel.objects.filter(
            current_stage=stage, is_deleted=False
        ).exists()
        or EmployeeWorkflowStageLogModel.objects.filter(
            stage=stage, workflow__is_deleted=False
        ).exists()
    )
    if stage_is_in_use:
        if request.headers.get("HX-Request"):
            return _render_workflow_steps_modal(request, stage.workflow_type, "This step is already in use and cannot be deleted.")
        return JsonResponse({"success": False, "error": "This step is already in use and cannot be deleted."})

    workflow_type = stage.workflow_type
    stage.delete()
    if request.headers.get("HX-Request"):
        return _render_workflow_steps_modal(request, workflow_type)
    return JsonResponse({"success": True})


@custom_login_required("dashboard_login")
@role_permission_required("change_workflowstagemodel")
@require_POST
def workflow_stage_reorder(request, pk, direction):
    if direction not in {"up", "down"}:
        return HttpResponseBadRequest("Invalid direction.")

    stage = get_object_or_404(WorkflowStageModel, id=pk)
    workflow_type = stage.workflow_type
    with transaction.atomic():
        stages = list(
            WorkflowStageModel.objects.select_for_update()
            .filter(workflow_type=workflow_type)
            .order_by("order", "id")
        )
        current_index = next(index for index, item in enumerate(stages) if item.pk == stage.pk)
        target_index = current_index + (-1 if direction == "up" else 1)
        if target_index < 0 or target_index >= len(stages):
            can_move = False
        else:
            can_move = True
            stages[current_index], stages[target_index] = stages[target_index], stages[current_index]
            _save_workflow_stage_order(stages, request.user)

    if not can_move:
        if request.headers.get("HX-Request"):
            return _render_workflow_steps_modal(request, workflow_type, "Cannot move further.")
        return JsonResponse({"success": False, "error": "Cannot move further."})

    if request.headers.get("HX-Request"):
        return _render_workflow_steps_modal(request, workflow_type)
    return JsonResponse({"success": True})


def _save_workflow_stage_order(stages, user):
    if not stages:
        return

    temporary_order = max(stage.order for stage in stages) + len(stages) + 1
    for index, stage in enumerate(stages):
        stage.order = temporary_order + index
        stage.updated_by = user
        stage.save(update_fields=["order", "updated_by", "updated_at"])

    for order, stage in enumerate(stages, start=1):
        stage.order = order
        stage.save(update_fields=["order", "updated_at"])


@custom_login_required("dashboard_login")
@role_permission_required("change_workflowstagemodel")
@require_POST
def workflow_stage_move(request, pk, position):
    stage = get_object_or_404(WorkflowStageModel, id=pk)
    workflow_type = stage.workflow_type

    with transaction.atomic():
        stages = list(
            WorkflowStageModel.objects.select_for_update()
            .filter(workflow_type=workflow_type)
            .order_by("order", "id")
        )
        current_index = next(index for index, item in enumerate(stages) if item.pk == stage.pk)
        target_index = position - 1
        if target_index < 0 or target_index >= len(stages):
            return HttpResponseBadRequest("Invalid workflow step position.")

        moved_stage = stages.pop(current_index)
        stages.insert(target_index, moved_stage)
        if current_index != target_index:
            _save_workflow_stage_order(stages, request.user)

    if request.headers.get("HX-Request"):
        return _render_workflow_steps_modal(request, workflow_type)
    return JsonResponse({"success": True, "order": position})