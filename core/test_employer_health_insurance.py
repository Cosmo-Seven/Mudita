from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase
from django.urls import reverse

from models.employee_models import EmployeeModel
from models.employer_models import EmployerModel
from models.role_models import RoleModel


class EmployerHealthInsuranceTests(TestCase):
    def setUp(self):
        role = RoleModel.objects.create(name="Employer Health Insurance Manager")
        permissions = Permission.objects.filter(
            codename__in=[
                "add_employermodel",
                "change_employermodel",
                "view_employermodel",
                "add_employeemodel",
                "change_employeemodel",
                "view_employeemodel",
            ]
        )
        role.permissions.add(*permissions)
        self.user = get_user_model().objects.create_user(
            username="health-insurance-manager",
            email="health-insurance-manager@example.com",
            password="StrongPass123!",
            role=role,
            is_staff=True,
        )
        self.client.force_login(self.user)

    def test_employer_create_and_update_save_insurance_and_hospital_details(self):
        response = self.client.post(
            reverse("employer_create"),
            {
                "name_en": "Health Insurance Employer",
                "name_th": "အလုပ်ရှင်",
                "phone": "",
                "insurance_type": "Social Security",
                "social_security_hospital": "Central Hospital",
                "hospital_location": "Bangkok",
            },
        )

        self.assertRedirects(response, reverse("employer_list"))
        employer = EmployerModel.objects.get(name_en="Health Insurance Employer")
        self.assertEqual(employer.insurance_type, "Social Security")
        self.assertEqual(employer.social_security_hospital, "Central Hospital")
        self.assertEqual(employer.hospital_location, "Bangkok")

        response = self.client.get(reverse("employer_update", args=[employer.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'name="insurance_type" value="Social Security"')
        self.assertContains(
            response,
            'name="social_security_hospital" value="Central Hospital"',
        )
        self.assertContains(response, 'name="hospital_location" value="Bangkok"')

        response = self.client.post(
            reverse("employer_update", args=[employer.pk]),
            {
                "name_en": employer.name_en,
                "name_th": employer.name_th,
                "phone": "",
                "insurance_type": "Private",
                "social_security_hospital": "City Hospital",
                "hospital_location": "Chiang Mai",
            },
        )

        self.assertRedirects(response, reverse("employer_list"))
        employer.refresh_from_db()
        self.assertEqual(employer.insurance_type, "Private")
        self.assertEqual(employer.social_security_hospital, "City Hospital")
        self.assertEqual(employer.hospital_location, "Chiang Mai")

    def test_employee_forms_show_health_details_for_the_selected_employer(self):
        employer = EmployerModel.objects.create(
            name_en="Selected Employer",
            name_th="အလုပ်ရှင်",
            insurance_type="Social Security",
            social_security_hospital="Central Hospital",
            hospital_location="Bangkok",
            created_by=self.user,
        )

        create_response = self.client.get(reverse("employee_create"))

        self.assertEqual(create_response.status_code, 200)
        self.assertContains(
            create_response,
            f'data-insurance-type="Social Security"',
        )
        self.assertContains(
            create_response,
            'data-hospital-name="Central Hospital"',
        )
        self.assertContains(
            create_response,
            'data-hospital-location="Bangkok"',
        )
        self.assertContains(create_response, "updateEmployerHealthInfo")
        self.assertNotContains(create_response, 'name="insurance_type"')
        self.assertNotContains(create_response, 'name="diagnosed_hospital"')

        employee = EmployeeModel.objects.create(
            employer=employer,
            full_name_en="Existing Employee",
            created_by=self.user,
        )
        update_response = self.client.get(
            reverse("employee_update", args=[employee.pk])
        )

        self.assertEqual(update_response.status_code, 200)
        self.assertContains(update_response, 'selected')
        self.assertContains(
            update_response,
            'data-hospital-name="Central Hospital"',
        )
        self.assertContains(
            update_response,
            'data-hospital-location="Bangkok"',
        )
        self.assertContains(update_response, "updateEmployerHealthInfo")

    def test_employee_insurance_filter_uses_the_employers_insurance_type(self):
        selected_employer = EmployerModel.objects.create(
            name_en="Social Security Employer",
            name_th="အလုပ်ရှင်",
            insurance_type="Social Security",
            created_by=self.user,
        )
        other_employer = EmployerModel.objects.create(
            name_en="Private Insurance Employer",
            name_th="အလုပ်ရှင်",
            insurance_type="Private",
            created_by=self.user,
        )
        matching_employee = EmployeeModel.objects.create(
            employer=selected_employer,
            full_name_en="Matching Employee",
            created_by=self.user,
        )
        EmployeeModel.objects.create(
            employer=other_employer,
            full_name_en="Other Employee",
            created_by=self.user,
        )
        matching_employee.profile.insurance_type = "Private"
        matching_employee.profile.save()

        response = self.client.get(
            reverse("employee_list"),
            {"insurance_type": "Social Security"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            list(response.context["employees"].object_list),
            [matching_employee],
        )
        self.assertCountEqual(
            response.context["insurance_types"],
            ["Private", "Social Security"],
        )

    def test_data_entry_forms_do_not_color_field_labels_as_danger(self):
        employer = EmployerModel.objects.create(
            name_en="Form Label Employer",
            name_th="အလုပ်ရှင်",
            created_by=self.user,
        )
        employee = EmployeeModel.objects.create(
            employer=employer,
            full_name_en="Form Label Employee",
            created_by=self.user,
        )
        form_urls = [
            reverse("employee_create"),
            reverse("employee_update", args=[employee.pk]),
            reverse("employer_create"),
            reverse("employer_update", args=[employer.pk]),
            reverse("employer_detail", args=[employer.pk]),
        ]

        for url in form_urls:
            with self.subTest(url=url):
                response = self.client.get(url)

                self.assertEqual(response.status_code, 200)
                self.assertNotContains(
                    response,
                    'class="form-label text-danger"',
                )
