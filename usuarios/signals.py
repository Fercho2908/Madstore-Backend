def crear_roles_post_migrate(sender, **kwargs):
    from .roles import crear_roles_por_defecto

    crear_roles_por_defecto()


def crear_perfil_usuario(sender, instance, created, raw=False, **kwargs):
    if raw:
        return

    from django.utils import timezone

    from .models import PerfilUsuario

    perfil, _ = PerfilUsuario.objects.get_or_create(usuario=instance)
    if created and instance.is_superuser and not perfil.email_verificado:
        perfil.email_verificado = True
        perfil.email_verificado_en = timezone.now()
        perfil.save(update_fields=['email_verificado', 'email_verificado_en'])
