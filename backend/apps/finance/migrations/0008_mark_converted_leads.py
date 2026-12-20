from django.db import migrations


def mark_converted_leads(apps, schema_editor):
    Lead = apps.get_model("finance", "Lead")
    Lead.objects.using(schema_editor.connection.alias).filter(
        customer__isnull=False, stage="new"
    ).update(stage="won")


class Migration(migrations.Migration):
    dependencies = [
        ("finance", "0007_lead_follow_up_lead_notes_lead_owner_lead_source_and_more")
    ]
    operations = [migrations.RunPython(mark_converted_leads, migrations.RunPython.noop)]
