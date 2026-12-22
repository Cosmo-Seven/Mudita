from datetime import date

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase


class EmployeeProfileDataMigrationTests(TransactionTestCase):
    migrate_from = [("core", "0018_account_deletion_requests")]
    migrate_to = [("core", "0020_move_employee_profile_data")]

    def setUp(self):
        super().setUp()
        executor = MigrationExecutor(connection)
        executor.migrate(self.migrate_from)
        old_apps = executor.loader.project_state(self.migrate_from).apps

        Employer = old_apps.get_model("core", "EmployerModel")
        Nationality = old_apps.get_model("core", "NationalityModel")
        Employee = old_apps.get_model("core", "EmployeeModel")
        employer = Employer.objects.create(name_en="Migration Employer", name_th="Employer")
        nationality = Nationality.objects.create(name="Myanmar", country_code="MM")
        employee = Employee.objects.create(
            employer=employer,
            full_name_en="Migration Employee",
            phone="0812345678",
            nationality_id=nationality.pk,
            date_of_birth=date(1995, 3, 10),
            bank_account_number="123456",
            photo="employee_photos/migration.png",
        )
        self.employee_id = employee.pk

        executor = MigrationExecutor(connection)
        executor.migrate(self.migrate_to)
        self.apps = executor.loader.project_state(self.migrate_to).apps

    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())
        super().tearDown()

    def test_existing_employee_profile_fields_are_preserved(self):
        EmployeeProfile = self.apps.get_model("core", "EmployeeProfileModel")
        profile = EmployeeProfile.objects.get(employee_id=self.employee_id)

        self.assertEqual(profile.phone, "0812345678")
        self.assertEqual(profile.nationality.name, "Myanmar")
        self.assertEqual(profile.date_of_birth, date(1995, 3, 10))
        self.assertEqual(profile.bank_account_number, "123456")
        self.assertEqual(profile.photo.name, "employee_photos/migration.png")
