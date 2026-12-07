from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from usuarios.roles import Rol, asignar_rol, rol_de


class Command(BaseCommand):
    help = 'Asigna un rol a un usuario existente.'

    def add_arguments(self, parser):
        parser.add_argument('username')
        parser.add_argument('rol', choices=[rol.lower() for rol in Rol.TODOS])

    def handle(self, *args, **options):
        User = get_user_model()
        username = options['username']
        rol = next(
            rol for rol in Rol.TODOS if rol.lower() == options['rol'].lower()
        )

        try:
            user = User.objects.get(username=username)
        except User.DoesNotExist as exc:
            raise CommandError(f'No existe el usuario {username}.') from exc

        asignar_rol(user, rol)
        self.stdout.write(
            self.style.SUCCESS(
                f'{username}: rol {rol_de(user)} asignado correctamente.',
            ),
        )
