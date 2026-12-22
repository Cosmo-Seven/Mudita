"""Reset all workflow type definitions and their stages back to the exact
built-in defaults.

Wipes existing workflow jobs, employee enrollments and stage logs so the whole
workflow setup starts from a clean, correct state, then re-seeds the workflows
defined in DEFAULT_WORKFLOW_TYPES together with their authoritative stage lists.
"""
from django.core.management.base import BaseCommand
from django.db import transaction

from core.models import (
    EmployeeWorkflowModel,
    EmployeeWorkflowStageLogModel,
    WorkflowJobModel,
    WorkflowStageModel,
    WorkflowTypeModel,
)
from views.dashboard.workflow_job_views import ensure_default_workflow_types

class Command(BaseCommand):
    help = (
        "Delete every workflow type/stage and re-seed the exact built-in "
        "defaults (also clears workflow jobs and employee enrollments)."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--yes",
            action="store_true",
            help="Confirm the destructive reset (required to actually run).",
        )

    def handle(self, *args, **options):
        if not options["yes"]:
            self.stdout.write(
                self.style.WARNING(
                    "This will DELETE all workflow types, stages, jobs, employee "
                    "workflow records and stage logs, then re-seed the defaults.\n"
                    "Re-run with:  python manage.py reset_workflow_types --yes"
                )
            )
            return

        with transaction.atomic():
            logs = EmployeeWorkflowStageLogModel.objects.all().delete()
            enrollments = EmployeeWorkflowModel.objects.all().delete()
            jobs = WorkflowJobModel.objects.all().delete()
            stages = WorkflowStageModel.objects.all().delete()
            types = WorkflowTypeModel.objects.all().delete()

        self.stdout.write(
            self.style.SUCCESS(
                f"Deleted -> workflow types: {types[0]}, stages: {stages[0]}, "
                f"jobs: {jobs[0]}, enrollments: {enrollments[0]}, logs: {logs[0]}"
            )
        )

        created = ensure_default_workflow_types()

        self.stdout.write(
            self.style.SUCCESS(
                f"Re-seeded {created.count()} workflow types with their exact stages:"
            )
        )
        for wf in created:
            names = list(wf.stages.order_by("order").values_list("name", flat=True))
            self.stdout.write(
                f"  [{wf.order}] {wf.name} ({wf.code}) -> {len(names)} stages"
            )
            for idx, name in enumerate(names, start=1):
                self.stdout.write(f"        {idx}. {name}")