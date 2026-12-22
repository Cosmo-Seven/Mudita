from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0020_move_employee_profile_data"),
    ]

    operations = [
        migrations.AddField(
            model_name="employeerequestmodel",
            name="seen_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="accountdeletionrequestmodel",
            name="seen_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]
