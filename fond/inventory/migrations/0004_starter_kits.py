from django.db import migrations


def starter_kits(apps, schema_editor):
    Asset = apps.get_model("inventory", "Asset")
    Kit = apps.get_model("inventory", "Kit")
    for title, codes in [
        ("Измерение сигнала", ["EQ-017", "EQ-041"]),
        ("Температура и напряжение", ["EQ-042", "EQ-054"]),
        ("Частотный анализ", ["EQ-071", "EQ-073", "EQ-074"]),
    ]:
        items = list(Asset.objects.filter(code__in=codes))
        if len(items) == len(codes) and len({a.lab_id for a in items}) == 1:
            kit, created = Kit.objects.get_or_create(title=title, lab_id=items[0].lab_id)
            if created:
                kit.items.set(items)


class Migration(migrations.Migration):
    dependencies = [("inventory", "0003_kits")]
    operations = [migrations.RunPython(starter_kits, migrations.RunPython.noop)]
