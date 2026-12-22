from django.db import models

from models.base_models import BaseModel


class AccountDeletionRequestModel(BaseModel):
    STATUS_CHOICES = (
        ("pending", "Pending"),
        ("in_review", "In review"),
        ("completed", "Completed"),
        ("rejected", "Rejected"),
    )

    email = models.EmailField()
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default="pending"
    )
    staff_note = models.TextField(blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    seen_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.email} — {self.get_status_display()}"

    class Meta:
        app_label = "core"
        db_table = "account_deletion_requests"
        ordering = ["-created_at"]
        verbose_name = "Account Deletion Request"
        verbose_name_plural = "Account Deletion Requests"
