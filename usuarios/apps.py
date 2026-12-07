from django.apps import AppConfig
from django.contrib.auth import get_user_model
from django.db.models.signals import post_migrate, post_save


class UsuariosConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'usuarios'

    def ready(self):
        from .signals import crear_perfil_usuario, crear_roles_post_migrate

        post_migrate.connect(
            crear_roles_post_migrate,
            sender=self,
            dispatch_uid='usuarios.crear_roles_post_migrate',
        )
        post_save.connect(
            crear_perfil_usuario,
            sender=get_user_model(),
            dispatch_uid='usuarios.crear_perfil_usuario',
        )
