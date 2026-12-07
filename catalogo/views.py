from decimal import Decimal, InvalidOperation

from django.db.models import Count, ProtectedError, Q
from rest_framework import filters, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from usuarios.permissions import EsAdministrador, EsPersonalInterno
from usuarios.roles import Rol, rol_de

from .models import Categoria, Producto
from .serializers import (
    CategoriaSerializer,
    ProductoAdminSerializer,
    ProductoPublicoSerializer,
)
from .services.disponibilidad import (
    CONSULTAR,
    DISPONIBLE,
    NO_DISPONIBLE,
    con_disponibilidad,
    reserva_horas,
)


class CategoriaViewSet(viewsets.ModelViewSet):
    serializer_class = CategoriaSerializer
    search_fields = ('nombre', 'descripcion')
    filter_backends = (filters.SearchFilter, filters.OrderingFilter)
    ordering_fields = ('nombre', 'orden')

    def get_queryset(self):
        return Categoria.objects.annotate(productos_count=Count('productos'))

    def get_permissions(self):
        if self.action in ('list', 'retrieve'):
            return [AllowAny()]
        if self.action == 'destroy':
            return [EsAdministrador()]
        return [EsPersonalInterno()]

    def destroy(self, request, *args, **kwargs):
        try:
            return super().destroy(request, *args, **kwargs)
        except ProtectedError:
            return Response(
                {'detail': 'La categoría tiene productos asociados.'},
                status=status.HTTP_400_BAD_REQUEST,
            )


class ProductoViewSet(viewsets.ModelViewSet):
    search_fields = ('nombre_producto', 'resumen', 'categoria__nombre')
    filter_backends = (filters.SearchFilter, filters.OrderingFilter)
    ordering_fields = (
        'nombre_producto',
        'precio_usd',
        'disponible',
        'destacado',
    )
    ordering = ('-destacado', 'nombre_producto')

    def get_queryset(self):
        queryset = con_disponibilidad(
            Producto.objects.select_related('categoria')
        )
        params = self.request.query_params

        ids = params.get('ids')
        if ids is not None and ids != '':
            tokens = [valor.strip() for valor in ids.split(',') if valor.strip()]
            if any(not token.isdigit() for token in tokens):
                raise ValidationError(
                    {'ids': 'Debe contener solo identificadores numéricos.'}
                )
            queryset = queryset.filter(
                id_producto__in=[int(token) for token in tokens]
            )

        categoria = params.get('categoria')
        if categoria:
            filtro = Q(categoria__nombre__iexact=categoria)
            filtro |= Q(categoria__slug__iexact=categoria)
            if categoria.isdigit():
                filtro |= Q(categoria_id=int(categoria))
            queryset = queryset.filter(filtro)

        destacado = params.get('destacado')
        if destacado is not None:
            destacado = destacado.lower()
            if destacado in ('1', 'true', 'si', 'sí'):
                queryset = queryset.filter(destacado=True)
            elif destacado in ('0', 'false', 'no'):
                queryset = queryset.filter(destacado=False)

        disponible = params.get('disponible')
        if disponible is not None:
            disponible = disponible.lower()
            if disponible in ('1', 'true', 'si', 'sí'):
                queryset = queryset.filter(estado_disponibilidad=DISPONIBLE)
            elif disponible in ('0', 'false', 'no'):
                queryset = queryset.exclude(estado_disponibilidad=DISPONIBLE)

        precio_min = params.get('precio_min')
        if precio_min is not None and precio_min != '':
            try:
                valor = Decimal(precio_min)
            except (InvalidOperation, ValueError):
                raise ValidationError(
                    {'precio_min': 'Debe ser un número válido.'}
                )
            if not valor.is_finite():
                raise ValidationError(
                    {'precio_min': 'Debe ser un número válido.'}
                )
            queryset = queryset.filter(precio_usd__gte=valor)

        precio_max = params.get('precio_max')
        if precio_max is not None and precio_max != '':
            try:
                valor = Decimal(precio_max)
            except (InvalidOperation, ValueError):
                raise ValidationError(
                    {'precio_max': 'Debe ser un número válido.'}
                )
            if not valor.is_finite():
                raise ValidationError(
                    {'precio_max': 'Debe ser un número válido.'}
                )
            queryset = queryset.filter(precio_usd__lte=valor)

        return queryset

    def get_serializer_class(self):
        if self.action in ('list', 'retrieve'):
            if rol_de(self.request.user) in Rol.INTERNOS:
                return ProductoAdminSerializer
            return ProductoPublicoSerializer
        return ProductoAdminSerializer

    def get_permissions(self):
        if self.action in ('list', 'retrieve', 'disponibilidad'):
            return [AllowAny()]
        if self.action == 'destroy':
            return [EsAdministrador()]
        return [EsPersonalInterno()]

    def destroy(self, request, *args, **kwargs):
        try:
            return super().destroy(request, *args, **kwargs)
        except ProtectedError:
            return Response(
                {
                    'detail': (
                        'El producto está asociado a una cotización y no '
                        'puede eliminarse.'
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

    @action(detail=True, methods=['get'], permission_classes=[AllowAny])
    def disponibilidad(self, request, pk=None):
        producto = self.get_object()
        estado = getattr(producto, 'estado_disponibilidad', DISPONIBLE)
        if estado == NO_DISPONIBLE:
            mensaje = 'Agotado. Escríbenos para avisarte cuando repongamos.'
        elif estado == CONSULTAR:
            mensaje = (
                'Unidades apartadas por cotizaciones vigentes. '
                'Consulta disponibilidad por WhatsApp.'
            )
        else:
            mensaje = 'Disponibilidad confirmada en tienda.'
        return Response({
            'id_producto': producto.id_producto,
            'disponible': estado == DISPONIBLE,
            'estado_disponibilidad': estado,
            'mensaje': mensaje,
        })


class CatalogoConfigView(APIView):
    """Configuración pública del catálogo (plazo de reserva de stock)."""

    permission_classes = [AllowAny]

    def get(self, request):
        horas = reserva_horas()
        response = Response({
            'reserva_horas': horas,
            'reserva_mensaje': (
                f'Al cotizar, apartamos las unidades por {horas} h. '
                'Si no se finaliza la compra, vuelven a estar disponibles.'
            ),
        })
        response['Cache-Control'] = 'public, max-age=300'
        return response