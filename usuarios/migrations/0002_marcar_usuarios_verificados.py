from django.db import migrations
from django.utils import timezone


def marcar_usuarios_existentes_verificados(apps, schema_editor):
    User = apps.get_model('auth', 'User')
    PerfilUsuario = apps.get_model('usuarios', 'PerfilUsuario')

    existentes = set(
        PerfilUsuario.objects.values_list('usuario_id', flat=True)
    )
    ahora = timezone.now()
    perfiles = [
        PerfilUsuario(
            usuario_id=user.pk,
            email_verificado=True,
            email_verificado_en=ahora,
        )
        for user in User.objects.exclude(pk__in=existentes).iterator()
    ]
    PerfilUsuario.objects.bulk_create(perfiles)


class Migration(migrations.Migration):

    dependencies = [
        ('usuarios', '0001_initial'),
    ]

    operations = [
        migrations.RunPython(
            marcar_usuarios_existentes_verificados,
            migrations.RunPython.noop,
        ),
    ]
