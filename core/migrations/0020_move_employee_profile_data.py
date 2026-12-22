from django.db import migrations


PROFILE_FIELDS = (
    "title_th",
    "name_th",
    "prefix_en",
    "name_suffix_en",
    "photo",
    "height_cm",
    "weight_kg",
    "father_name",
    "mother_name",
    "gender",
    "date_of_birth",
    "phone",
    "nationality_id",
    "passport_issue_place",
    "passport_issue_date",
    "visa_type",
    "visa_issue_place",
    "visa_stamp_date",
    "visa_number",
    "job_position",
    "job_description",
    "ra_number",
    "pakan_expiry_date",
    "application_number",
    "worker_employer_code",
    "bank_name",
    "bank_account_number",
    "worker_reference_number",
    "insurance_type",
    "diagnosed_hospital",
)


def move_profile_data_to_profile(apps, schema_editor):
    Employee = apps.get_model("core", "EmployeeModel")
    EmployeeProfile = apps.get_model("core", "EmployeeProfileModel")
    database = schema_editor.connection.alias

    for employee in Employee.objects.using(database).all().iterator():
        values = {field: getattr(employee, field) for field in PROFILE_FIELDS}
        profile = EmployeeProfile.objects.using(database).create(
            employee_id=employee.pk,
            **values,
        )
        EmployeeProfile.objects.using(database).filter(pk=profile.pk).update(
            created_by_id=employee.created_by_id,
            updated_by_id=employee.updated_by_id,
            deleted_by_id=employee.deleted_by_id,
            created_at=employee.created_at,
            updated_at=employee.updated_at,
            deleted_at=employee.deleted_at,
            is_deleted=employee.is_deleted,
        )


def move_profile_data_back(apps, schema_editor):
    Employee = apps.get_model("core", "EmployeeModel")
    EmployeeProfile = apps.get_model("core", "EmployeeProfileModel")
    database = schema_editor.connection.alias

    for profile in EmployeeProfile.objects.using(database).all().iterator():
        values = {field: getattr(profile, field) for field in PROFILE_FIELDS}
        Employee.objects.using(database).filter(pk=profile.employee_id).update(
            **values
        )


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0019_employee_excel_profile"),
    ]

    operations = [
        migrations.RunPython(move_profile_data_to_profile, move_profile_data_back),
        migrations.RemoveField(model_name="employeemodel", name="application_number"),
        migrations.RemoveField(model_name="employeemodel", name="bank_account_number"),
        migrations.RemoveField(model_name="employeemodel", name="bank_name"),
        migrations.RemoveField(model_name="employeemodel", name="date_of_birth"),
        migrations.RemoveField(model_name="employeemodel", name="diagnosed_hospital"),
        migrations.RemoveField(model_name="employeemodel", name="father_name"),
        migrations.RemoveField(model_name="employeemodel", name="gender"),
        migrations.RemoveField(model_name="employeemodel", name="height_cm"),
        migrations.RemoveField(model_name="employeemodel", name="insurance_type"),
        migrations.RemoveField(model_name="employeemodel", name="job_description"),
        migrations.RemoveField(model_name="employeemodel", name="job_position"),
        migrations.RemoveField(model_name="employeemodel", name="mother_name"),
        migrations.RemoveField(model_name="employeemodel", name="name_suffix_en"),
        migrations.RemoveField(model_name="employeemodel", name="name_th"),
        migrations.RemoveField(model_name="employeemodel", name="nationality"),
        migrations.RemoveField(model_name="employeemodel", name="pakan_expiry_date"),
        migrations.RemoveField(model_name="employeemodel", name="passport_issue_date"),
        migrations.RemoveField(model_name="employeemodel", name="passport_issue_place"),
        migrations.RemoveField(model_name="employeemodel", name="phone"),
        migrations.RemoveField(model_name="employeemodel", name="photo"),
        migrations.RemoveField(model_name="employeemodel", name="prefix_en"),
        migrations.RemoveField(model_name="employeemodel", name="ra_number"),
        migrations.RemoveField(model_name="employeemodel", name="title_th"),
        migrations.RemoveField(model_name="employeemodel", name="visa_issue_place"),
        migrations.RemoveField(model_name="employeemodel", name="visa_number"),
        migrations.RemoveField(model_name="employeemodel", name="visa_stamp_date"),
        migrations.RemoveField(model_name="employeemodel", name="visa_type"),
        migrations.RemoveField(model_name="employeemodel", name="weight_kg"),
        migrations.RemoveField(model_name="employeemodel", name="worker_employer_code"),
        migrations.RemoveField(model_name="employeemodel", name="worker_reference_number"),
    ]
