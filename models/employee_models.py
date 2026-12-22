from django.db import models
from django.utils.text import slugify
from django.db.models.signals import post_save
from django.dispatch import receiver
from models.base_models import BaseModel
from models.employer_models import EmployerModel
from models.attachment_models import AddressModel, DocumentModel
from django.contrib.contenttypes.fields import GenericRelation
from datetime import date

class NationalityModel(BaseModel):
    name = models.CharField(max_length=100)
    country_code = models.CharField(max_length=3, null=True, blank=True)

    def __str__(self):
        return self.name

    class Meta:
        app_label = "core"
        db_table = "nationalities"
        verbose_name = "Nationality"
        verbose_name_plural = "Nationalities"


class EmployeeModel(BaseModel):
    STATUS_CHOICES = (
        ("registration_pending", "Registration Pending"),
        ("active", "Active (Confirmed)"),
        ("renewal_pending", "Renewal Pending"),
        ("terminated", "Terminated/Resigned"),
    )
    employer = models.ForeignKey(
        EmployerModel,
        on_delete=models.PROTECT,
        related_name="employees",
        null=True,
        blank=True,
    )
    team = models.ForeignKey(
        "core.TeamModel",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="employees",
    )
    user = models.OneToOneField(
        "core.UserModel", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="employee_profile",
    )

    full_name_en = models.CharField(max_length=255)

    # --- Passport & Visa ---
    passport_number = models.CharField(max_length=50, null=True, blank=True)
    new_passport_number = models.CharField(max_length=50, null=True, blank=True)
    passport_expiry_date = models.DateField(null=True, blank=True)
    new_passport_expiry_date = models.DateField(null=True, blank=True)
    pink_card_number = models.CharField(max_length=50, null=True, blank=True)
    visa_issue_date = models.DateField(null=True, blank=True)
    visa_expiry_date = models.DateField(null=True, blank=True)

    # --- Employment Info & Documents ---
    start_date = models.DateField(null=True, blank=True)
    employee_number = models.CharField(max_length=50, null=True, blank=True)
    work_permit_number = models.CharField(max_length=50, null=True, blank=True)
    work_permit_issue_date = models.DateField(null=True, blank=True)
    work_permit_expiry_date = models.DateField(null=True, blank=True)
    report_90day_date = models.DateField(null=True, blank=True)
    report_90day_start_date = models.DateField(null=True, blank=True)
    report_90day_last_notified_at = models.DateTimeField(null=True, blank=True)
    work_permit_type = models.CharField(max_length=100, null=True, blank=True)
    pakan_number = models.CharField(max_length=50, null=True, blank=True)
    identification_number = models.CharField(max_length=50, null=True, blank=True)
    tax_id_number = models.CharField(max_length=50, null=True, blank=True)
    work_department = models.CharField(max_length=255, null=True, blank=True)
    internal_note = models.TextField(null=True, blank=True)

    # --- Login Info (outsource system) ---
    login_email = models.EmailField(null=True, blank=True)

    status = models.CharField(max_length=25, choices=STATUS_CHOICES, default="registration_pending")

    addresses = GenericRelation(AddressModel)
    documents = GenericRelation(DocumentModel)

    def __str__(self):
        return self.full_name_en

    @property
    def profile(self):
        try:
            return self.employee_details
        except EmployeeProfileModel.DoesNotExist:
            return None

    class Meta:
        app_label = "core"
        db_table = "employees"
        verbose_name = "Employee"
        verbose_name_plural = "Employees"


    @property
    def translation_key(self):
        return slugify(self.full_name_en).replace("-", "_").lower()

    @property
    def age(self):
        from datetime import date
        profile = self.profile
        if not profile or not profile.date_of_birth:
            return None
        today = date.today()
        return today.year - profile.date_of_birth.year - (
            (today.month, today.day) < (profile.date_of_birth.month, profile.date_of_birth.day)
        )

    def _expiry_status(self, expiry_date, warn_days=90):
        if not expiry_date:
            return "unknown"
        days_left = (expiry_date - date.today()).days
        if days_left < 0:
            return "expired"
        if days_left <= warn_days:
            return "expiring_soon"
        return "valid"

    @property
    def passport_status(self):
        return self._expiry_status(self.passport_expiry_date)

    @property
    def visa_status(self):
        return self._expiry_status(self.visa_expiry_date)

    @property
    def work_permit_status(self):
        return self._expiry_status(self.work_permit_expiry_date)

    @property
    def pakan_status(self):
        profile = self.profile
        return self._expiry_status(profile.pakan_expiry_date if profile else None)

    @property
    def new_passport_status(self):
        return self._expiry_status(self.new_passport_expiry_date)

    @property
    def has_exchanged_red_passport(self):
        return bool(self.new_passport_number)

    @property
    def has_bank_account(self):
        profile = self.profile
        return bool(profile and profile.bank_name and profile.bank_account_number)

    @property
    def has_pink_card(self):
        # True / False (select) သိမ်းထားသည်။ legacy နံပါတ် တန်ဖိုးများကို True အဖြစ် ဆက်ယူဆ
        value = str(self.pink_card_number or "").strip().lower()
        return bool(value) and value != "false"

    @property
    def days_until_90day_report(self):
        if not self.report_90day_date:
            return None
        return (self.report_90day_date - date.today()).days


class EmployeeProfileModel(BaseModel):
    GENDER_CHOICES = (("male", "Male"), ("female", "Female"))

    employee = models.OneToOneField(
        EmployeeModel,
        on_delete=models.CASCADE,
        related_name="employee_details",
    )
    title_th = models.CharField(max_length=20, null=True, blank=True)
    name_th = models.CharField(max_length=255, null=True, blank=True)
    prefix_en = models.CharField(max_length=20, null=True, blank=True)
    name_suffix_en = models.CharField(max_length=100, null=True, blank=True)
    photo = models.ImageField(upload_to="employee_photos", null=True, blank=True)
    height_cm = models.DecimalField(max_digits=5, decimal_places=1, null=True, blank=True)
    weight_kg = models.DecimalField(max_digits=5, decimal_places=1, null=True, blank=True)
    father_name = models.CharField(max_length=255, null=True, blank=True)
    mother_name = models.CharField(max_length=255, null=True, blank=True)
    gender = models.CharField(max_length=10, choices=GENDER_CHOICES, null=True, blank=True)
    date_of_birth = models.DateField(null=True, blank=True)
    phone = models.CharField(max_length=50, null=True, blank=True)
    nationality = models.ForeignKey(
        NationalityModel, on_delete=models.SET_NULL, null=True, blank=True
    )
    passport_issue_place = models.CharField(max_length=255, null=True, blank=True)
    passport_issue_date = models.DateField(null=True, blank=True)
    visa_type = models.CharField(max_length=100, null=True, blank=True)
    visa_issue_place = models.CharField(max_length=255, null=True, blank=True)
    visa_stamp_date = models.DateField(null=True, blank=True)
    visa_number = models.CharField(max_length=50, null=True, blank=True)
    job_position = models.CharField(max_length=255, null=True, blank=True)
    job_description = models.TextField(null=True, blank=True)
    ra_number = models.CharField(max_length=50, null=True, blank=True)
    pakan_expiry_date = models.DateField(null=True, blank=True)
    application_number = models.CharField(max_length=50, null=True, blank=True)
    worker_employer_code = models.CharField(max_length=50, null=True, blank=True)
    bank_name = models.CharField(max_length=255, null=True, blank=True)
    bank_account_number = models.CharField(max_length=50, null=True, blank=True)
    worker_reference_number = models.CharField(max_length=50, null=True, blank=True)
    insurance_type = models.CharField(max_length=100, null=True, blank=True)
    diagnosed_hospital = models.CharField(max_length=255, null=True, blank=True)

    def __str__(self):
        return f"{self.employee.full_name_en} profile"

    class Meta:
        app_label = "core"
        db_table = "employee_profiles"
        verbose_name = "Employee Profile"
        verbose_name_plural = "Employee Profiles"


@receiver(post_save, sender=EmployeeModel)
def ensure_employee_profile(sender, instance, created, **kwargs):
    if created:
        EmployeeProfileModel.objects.get_or_create(
            employee=instance,
            defaults={"created_by": instance.created_by},
        )


class Employee90DayReportModel(BaseModel):
    """အလုပ်သမား တစ်ဦးချင်း၏ 90-day report တင်ခဲ့သည့် ရက်စွဲမှတ်တမ်း (အကန့်အသတ်မရှိ)."""

    employee = models.ForeignKey(
        EmployeeModel,
        on_delete=models.CASCADE,
        related_name="report_90day_records",
    )
    report_date = models.DateField()

    def __str__(self):
        return f"{self.employee.full_name_en} - {self.report_date}"

    class Meta:
        app_label = "core"
        db_table = "employee_90day_reports"
        ordering = ["-report_date"]
        verbose_name = "90-Day Report"
        verbose_name_plural = "90-Day Reports"


class EmployeePakanModel(BaseModel):
    """အလုပ်သမား တစ်ဦးချင်း၏ အာမခံ (Pakan) သက်တမ်းတိုး မှတ်တမ်း (အကန့်အသတ်မရှိ)."""

    employee = models.ForeignKey(
        EmployeeModel,
        on_delete=models.CASCADE,
        related_name="pakan_records",
    )
    renew_date = models.DateField()
    expiry_date = models.DateField(null=True, blank=True)

    def __str__(self):
        return f"{self.employee.full_name_en} - {self.renew_date}"

    class Meta:
        app_label = "core"
        db_table = "employee_pakan_records"
        ordering = ["-renew_date"]
        verbose_name = "Pakan Renewal"
        verbose_name_plural = "Pakan Renewals"


class EmployeeRedPassportModel(BaseModel):
    """အလုပ်သမား တစ်ဦးချင်း၏ Red Passport လဲလှယ်မှု မှတ်တမ်း (အကန့်အသတ်မရှိ)."""

    employee = models.ForeignKey(
        EmployeeModel,
        on_delete=models.CASCADE,
        related_name="red_passport_records",
    )
    exchange_date = models.DateField()
    old_passport_expiry_date = models.DateField(null=True, blank=True)
    new_passport_number = models.CharField(max_length=50, null=True, blank=True)
    new_passport_expiry_date = models.DateField(null=True, blank=True)

    def __str__(self):
        return f"{self.employee.full_name_en} - {self.exchange_date}"

    class Meta:
        app_label = "core"
        db_table = "employee_red_passport_records"
        ordering = ["-exchange_date"]
        verbose_name = "Red Passport Exchange"
        verbose_name_plural = "Red Passport Exchanges"