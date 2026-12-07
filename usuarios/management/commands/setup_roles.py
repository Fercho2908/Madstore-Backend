from django.core.management.base import BaseCommand

from usuarios.roles import Rol, crear_roles_por_defecto, permisos_para_rol


class Command(BaseCommand):
    help = 'Crea o actualiza los grupos y permisos de los roles del sistema.'

    def handle(self, *args, **options):
        crear_roles_por_defecto()
        for rol in Rol.TODOS:
            self.stdout.write(
                self.style.SUCCESS(
                    f'{rol}: {len(permisos_para_rol(rol))} permisos',
                ),
            )
        self.stdout.write(self.style.SUCCESS('Roles configurados correctamente.'))
