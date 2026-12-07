from django.conf import settings
from django.db import migrations, models

ANTIGUO_A_NUEVO = {
    'Borrador': 'Enviado',
    'Convertido': 'Compra finalizada',
    'Revertida': 'Devolución',
}

NUEVO_A_ANTIGUO = {
    'Compra finalizada': 'Convertido',
    'Devolución': 'Revertida',
}


def mapear_estados(apps, schema_editor):
    Cotizacion = apps.get_model('preventa', 'Cotizacion')
    for antiguo, nuevo in ANTIGUO_A_NUEVO.items():
        Cotizacion.objects.filter(estado=antiguo).update(estado=nuevo)


def desmapear_estados(apps, schema_editor):
    Cotizacion = apps.get_model('preventa', 'Cotizacion')
    for nuevo, antiguo in NUEVO_A_ANTIGUO.items():
        Cotizacion.objects.filter(estado=nuevo).update(estado=antiguo)


class Migration(migrations.Migration):

    dependencies = [
        ('preventa', '0006_estadisticas_dashboard'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.RunPython(mapear_estados, desmapear_estados),
        migrations.AlterField(
            model_name='cotizacion',
            name='estado',
            field=models.CharField(
                choices=[
                    ('Enviado', 'Enviado'),
                    ('Compra finalizada', 'Compra finalizada'),
                    ('Devolución', 'Devolución'),
                ],
                default='Enviado',
                max_length=30,
            ),
        ),
        migrations.AddIndex(
            model_name='cotizacion',
            index=models.Index(fields=['estado'], name='cotizacion_estado_idx'),
        ),
    ]
