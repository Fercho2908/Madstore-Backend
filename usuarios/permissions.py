from rest_framework.permissions import BasePermission

from .roles import Rol, rol_de


class TieneRol(BasePermission):
    rol = None

    def has_permission(self, request, view):
        return rol_de(request.user) == self.rol


class EsCliente(TieneRol):
    rol = Rol.CLIENTE


class EsVentas(TieneRol):
    rol = Rol.VENTAS


class EsAdministrador(TieneRol):
    rol = Rol.ADMINISTRADOR


class EsPersonalInterno(BasePermission):
    def has_permission(self, request, view):
        return rol_de(request.user) in Rol.INTERNOS


class EsPropietarioOStaff(BasePermission):
    def has_object_permission(self, request, view, obj):
        if rol_de(request.user) in Rol.INTERNOS:
            return True

        if obj._meta.model_name == 'cliente':
            cliente = obj
        elif hasattr(obj, 'cliente'):
            cliente = obj.cliente
        elif hasattr(obj, 'interaccion'):
            cliente = obj.interaccion.cliente
        elif hasattr(obj, 'cotizacion'):
            cliente = obj.cotizacion.cliente
        else:
            cliente = None

        return cliente is not None and cliente.usuario_id == request.user.id
