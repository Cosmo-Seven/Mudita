from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase
from django.urls import reverse

from models.privacy_models import AccountDeletionRequestModel
from models.role_models import RoleModel


class PublicPrivacyPageTests(TestCase):
    def test_landing_and_privacy_pages_are_public_and_do_not_link_to_admin(self):
        landing = self.client.get(reverse("home"))
        privacy = self.client.get(reverse("privacy_policy"))

        self.assertEqual(landing.status_code, 200)
        self.assertContains(landing, "People first.")
        self.assertContains(landing, reverse("privacy_policy"))
        self.assertNotContains(landing, reverse("dashboard_login"))
        self.assertNotIn("employees", landing.context)
        self.assertEqual(privacy.status_code, 200)
        self.assertContains(privacy, "Information we handle")
        self.assertContains(privacy, reverse("account_deletion"))

    def test_deletion_form_creates_request_without_deactivating_account(self):
        user = get_user_model().objects.create_user(
            username="privacy-user",
            email="privacy-user@example.com",
            password="StrongPass123!",
        )

        response = self.client.post(
            reverse("account_deletion"),
            {"email": user.email, "confirmation": "on"},
        )

        self.assertRedirects(response, reverse("account_deletion"))
        deletion_request = AccountDeletionRequestModel.objects.get(email=user.email)
        self.assertEqual(deletion_request.status, "pending")
        user.refresh_from_db()
        self.assertTrue(user.is_active)

    def test_deletion_form_requires_valid_email_and_confirmation(self):
        response = self.client.post(
            reverse("account_deletion"),
            {"email": "not-an-email"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(AccountDeletionRequestModel.objects.count(), 0)

    def test_staff_can_review_deletion_request_without_automatic_deletion(self):
        role = RoleModel.objects.create(name="Privacy Request Reviewer")
        role.permissions.add(Permission.objects.get(codename="view_usermodel"))
        reviewer = get_user_model().objects.create_user(
            username="privacy-reviewer",
            email="privacy-reviewer@example.com",
            password="StrongPass123!",
            role=role,
            is_staff=True,
        )
        deletion_request = AccountDeletionRequestModel.objects.create(
            email="worker@example.com"
        )
        self.client.force_login(reviewer)

        response = self.client.post(
            reverse("account_deletion_request_list"),
            {
                "request_id": str(deletion_request.id),
                "status": "in_review",
                "staff_note": "Verify account ownership.",
            },
        )

        self.assertRedirects(response, reverse("account_deletion_request_list"))
        deletion_request.refresh_from_db()
        self.assertEqual(deletion_request.status, "in_review")
        self.assertEqual(deletion_request.staff_note, "Verify account ownership.")
