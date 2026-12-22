from django.db import models
from models.base_models import BaseModel
from models.employee_models import EmployeeModel
from models.employer_models import EmployerModel


class WorkflowTypeModel(BaseModel):
    """Tab ၄ ခု: Notification of joining/changing employer, Notification of departure,
    Import MOU, Renew MOU — dynamic lookup, admin ကနေ ထပ်ထည့်နိုင်"""
    code = models.SlugField(max_length=100, unique=True)
    name = models.CharField(max_length=255)
    order = models.PositiveIntegerField(default=0)

    group = models.CharField(max_length=50, default="employer_notification")
    icon = models.CharField(max_length=50, default="ti ti-chart-bar")
    subtitle = models.CharField(max_length=255, blank=True)

    def __str__(self):
        return self.name

    class Meta:
        app_label = "core"
        db_table = "workflow_types"
        ordering = ["order"]
        verbose_name = "Workflow Type"


class WorkflowStageModel(BaseModel):
    """'Submit a request' -> 'Pay' -> ... -> 'finish' စတဲ့ stage sequence.
    Workflow type တစ်ခုချင်းစီအတွက် stage set ကွဲနိုင်တာမို့ FK ချိတ်ထားတယ်"""
    workflow_type = models.ForeignKey(WorkflowTypeModel, on_delete=models.CASCADE, related_name="stages")
    name = models.CharField(max_length=255)
    order = models.PositiveIntegerField(default=0)
    is_terminal = models.BooleanField(default=False)     # "finish" stage
    is_cancel_stage = models.BooleanField(default=False)  # "Cancelled" state

    def __str__(self):
        return f"{self.workflow_type.code}: {self.name}"

    class Meta:
        app_label = "core"
        db_table = "workflow_stages"
        ordering = ["workflow_type", "order"]
        unique_together = ("workflow_type", "order")
        verbose_name = "Workflow Stage"


class WorkflowJobModel(BaseModel):
    workflow_type = models.ForeignKey(
        WorkflowTypeModel, on_delete=models.CASCADE, related_name="jobs"
    )
    employer = models.ForeignKey(
        EmployerModel, on_delete=models.CASCADE, related_name="workflow_jobs"
    )
    project_name = models.CharField(max_length=255, blank=True)

    def __str__(self):
        return self.project_name or f"{self.workflow_type.name} — {self.employer.name_en}"

    class Meta:
        app_label = "core"
        db_table = "workflow_jobs"
        verbose_name = "Workflow Job"
        verbose_name_plural = "Workflow Jobs"


class EmployeeWorkflowModel(BaseModel):
    """Employee တစ်ယောက်ရဲ့ workflow instance တစ်ခု (e.g. 'employer entry/change'
    process တစ်ခု စတင်ခြင်း) — employee တစ်ယောက်ကို workflow type တစ်ခုအောက်မှာ
    process အများကြီး run နိုင်တယ် (renew ထပ်လုပ်ရင် instance အသစ်)"""
    STATUS_CHOICES = (
        ("in_progress", "In Progress"),
        ("finished", "Finished"),
        ("cancelled", "Cancelled"),
    )

    employee = models.ForeignKey(EmployeeModel, on_delete=models.CASCADE, related_name="workflows")
    workflow_type = models.ForeignKey(WorkflowTypeModel, on_delete=models.PROTECT, related_name="workflows")
    workflow_job = models.ForeignKey(
        WorkflowJobModel, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="workflows",
    )
    current_stage = models.ForeignKey(WorkflowStageModel, on_delete=models.PROTECT, null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="in_progress")

    note = models.TextField(blank=True)
    project_name = models.CharField(max_length=255, blank=True)
    appointment_date = models.DateField(null=True, blank=True)
    contact_email = models.EmailField(blank=True)
    contact_phone = models.CharField(max_length=50, blank=True)

    def __str__(self):
        return f"{self.employee.full_name_en} — {self.workflow_type.name}"

    class Meta:
        app_label = "core"
        db_table = "employee_workflows"
        verbose_name = "Employee Workflow"

    # ---- Client-facing 3-state progress (Pending / In-Progress / Completed),
    # derived from status + whether any stage has been logged yet. "cancelled"
    # is reported separately since the client only asked for these 3 states. ----
    PROGRESS_PENDING = "pending"
    PROGRESS_IN_PROGRESS = "in_progress"
    PROGRESS_COMPLETED = "completed"
    PROGRESS_CANCELLED = "cancelled"

    @property
    def progress_label(self):
        if self.status == "cancelled":
            return self.PROGRESS_CANCELLED
        if self.status == "finished":
            return self.PROGRESS_COMPLETED
        if self.stage_logs.exists():
            return self.PROGRESS_IN_PROGRESS
        return self.PROGRESS_PENDING

    @classmethod
    def get_or_start(cls, employee, workflow_type, user=None, workflow_job=None):
        """Lazily enrolls an employee into a workflow type the first time any
        of its stages is touched, instead of requiring a separate 'enroll' step."""
        first_stage = workflow_type.stages.order_by("order").first()
        obj, created = cls.objects.filter(is_deleted=False).get_or_create(
            employee=employee,
            workflow_type=workflow_type,
            defaults={
                "current_stage": first_stage,
                "status": "in_progress",
                "created_by": user,
                "workflow_job": workflow_job,
                "project_name": workflow_job.project_name if workflow_job else "",
            },
        )
        if not created and workflow_job and obj.workflow_job_id != workflow_job.id:
            obj.workflow_job = workflow_job
            obj.project_name = workflow_job.project_name
            obj.updated_by = user
            obj.save(update_fields=["workflow_job", "project_name", "updated_by", "updated_at"])
        return obj, created

    def toggle_stage(self, stage, user=None):
        """Click a stage chip: marks just that one stage done, or undoes it if it
        is already done. Stages are independent — no earlier/later stage is
        touched. `current_stage` points at the earliest stage still pending and
        `status` stays in sync (finished once the last/terminal stage is done,
        reopened when a done stage is undone)."""
        stages = list(self.workflow_type.stages.order_by("order"))
        is_done = self.stage_logs.filter(stage=stage).exists()

        if is_done:
            self.stage_logs.filter(stage=stage).delete()
            if self.status == "finished":
                self.status = "in_progress"
        else:
            EmployeeWorkflowStageLogModel.objects.get_or_create(workflow=self, stage=stage)

        done_ids = set(self.stage_logs.values_list("stage_id", flat=True))
        next_stage = next((s for s in stages if s.id not in done_ids), None)
        self.current_stage = next_stage or (stages[-1] if stages else None)

        if done_ids and stages:
            last_done = stages[-1].id in done_ids or any(
                s.is_terminal and s.id in done_ids for s in stages
            )
            if last_done:
                self.status = "finished"
            elif self.status in ("finished", "cancelled"):
                self.status = "in_progress"

        self.updated_by = user
        self.save(update_fields=["current_stage", "status", "updated_by", "updated_at"])
        return self


class EmployeeWorkflowStageLogModel(BaseModel):
    """Stage တစ်ခုချင်းစီ ဖြတ်သန်းသွားတဲ့ history — checkmark (✓) logic ကို
    ဒီ table ကနေ ဆုံးဖြတ်တယ် (log ရှိရင် done, current_stage ဆိုရင် current, မရှိရင် pending)"""
    workflow = models.ForeignKey(EmployeeWorkflowModel, on_delete=models.CASCADE, related_name="stage_logs")
    stage = models.ForeignKey(WorkflowStageModel, on_delete=models.PROTECT)
    completed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        app_label = "core"
        db_table = "employee_workflow_stage_logs"
        unique_together = ("workflow", "stage")
        verbose_name = "Workflow Stage Log"


class EmployeeRequestModel(BaseModel):
    TYPE_CHOICES = (
        ("job_change", "Change job"),
        ("resignation", "Resignation"),
    )
    STATUS_CHOICES = (
        ("pending", "Pending"),
        ("approved", "Approved"),
        ("rejected", "Rejected"),
    )

    employee = models.ForeignKey(
        EmployeeModel, on_delete=models.CASCADE, related_name="requests"
    )
    request_type = models.CharField(max_length=20, choices=TYPE_CHOICES)
    reason = models.TextField()
    desired_job = models.CharField(max_length=255, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending")
    staff_note = models.TextField(blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    seen_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.employee.full_name_en} — {self.get_request_type_display()}"

    class Meta:
        app_label = "core"
        db_table = "employee_requests"
        ordering = ["-created_at"]
        verbose_name = "Employee Request"