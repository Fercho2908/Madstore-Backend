from django.contrib.auth.models import Group, Permission
from django.db import transaction


class Rol:
    CLIENTE = 'Cliente'
    VENTAS = 'Ventas'
    ADMINISTRADOR = 'Administrador'

    TODOS = (CLIENTE, VENTAS, ADMINISTRADOR)
    INTERNOS = (VENTAS, ADMINISTRADOR)
    CHOICES = (
        (CLIENTE, 'Cliente'),
        (VENTAS, 'Personal de ventas'),
        (ADMINISTRADOR, 'Administrador / Gerencia'),
    )


PERMISOS_POR_ROL = {
    Rol.CLIENTE: {
        'catalogo.view_categoria',
        'catalogo.view_producto',
        'preventa.add_interaccionpreventa',
        'preventa.view_interaccionpreventa',
        'preventa.add_cotizacion',
        'preventa.view_cotizacion',
        'preventa.add_detallecotizacion',
        'preventa.view_detallecotizacion',
    },
    Rol.VENTAS: {
        'catalogo.view_categoria',
        'catalogo.add_categoria',
        'catalogo.change_categoria',
        'catalogo.view_producto',
        'catalogo.add_producto',
        'catalogo.change_producto',
        'rag.view_documentorag',
        'rag.add_documentorag',
        'rag.change_documentorag',
        'preventa.add_cliente',
        'preventa.view_cliente',
        'preventa.change_cliente',
        'preventa.add_interaccionpreventa',
        'preventa.view_interaccionpreventa',
        'preventa.change_interaccionpreventa',
        'preventa.add_cotizacion',
        'preventa.view_cotizacion',
        'preventa.change_cotizacion',
        'preventa.add_detallecotizacion',
        'preventa.view_detallecotizacion',
        'preventa.change_detallecotizacion',
    },
}


def permisos_para_rol(rol):
    if rol == Rol.ADMINISTRADOR:
        return {
            f'{permiso.content_type.app_label}.{permiso.codename}'
            for permiso in Permission.objects.filter(
                content_type__app_label__in=('catalogo', 'preventa', 'rag'),
            ).select_related('content_type')
        }
    return set(PERMISOS_POR_ROL.get(rol, set()))


def _resolver_permisos(nombres):
    permisos = []
    for nombre in nombres:
        app_label, codename = nombre.split('.', 1)
        permiso = Permission.objects.filter(
            content_type__app_label=app_label,
            codename=codename,
        ).first()
        if permiso:
            permisos.append(permiso)
    return permisos


@transaction.atomic
def crear_roles_por_defecto():
    for rol in Rol.TODOS:
        grupo, _ = Group.objects.get_or_create(name=rol)
        grupo.permissions.set(_resolver_permisos(permisos_para_rol(rol)))


def rol_de(user):
    if not user or not user.is_authenticated:
        return None
    if user.is_superuser:
        return Rol.ADMINISTRADOR
    nombres = set(user.groups.values_list('name', flat=True))
    for rol in Rol.TODOS:
        if rol in nombres:
            return rol
    return None


@transaction.atomic
def asignar_rol(user, rol):
    if rol not in Rol.TODOS:
        raise ValueError(f'Rol desconocido: {rol}')

    grupo = Group.objects.get(name=rol)
    roles_previos = Group.objects.filter(name__in=Rol.TODOS).exclude(pk=grupo.pk)
    user.groups.remove(*roles_previos)
    user.groups.add(grupo)

    if not user.is_superuser:
        user.is_staff = rol in Rol.INTERNOS
        user.save(update_fields=['is_staff'])

    return user
