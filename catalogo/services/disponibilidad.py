from datetime import timedelta

from django.conf import settings
from django.db.models import (
    Case,
    CharField,
    F,
    IntegerField,
    Q,
    Sum,
    Value,
    When,
)
from django.db.models.functions import Coalesce
from django.utils import timezone

DISPONIBLE = 'disponible'
CONSULTAR = 'consultar'
NO_DISPONIBLE = 'no_disponible'


def reserva_horas():
    return int(getattr(settings, 'COTIZACION_RESERVA_VIDEZ_HORAS', 24))


def _desde_reserva():
    return timezone.now() - timedelta(hours=reserva_horas())


def reserva_activa_hasta(cotizacion):
    """Instante en que expira la reserva de una cotización, o None.

    Solo una cotización en estado Enviado y dentro de la ventana de validez
    aparta unidades. La regla coincide exactamente con el filtro de
    disponibilidad (``fecha_creacion >= now - reserva_horas``).
    """
    from preventa.models import Cotizacion

    if getattr(cotizacion, 'estado', None) != Cotizacion.Estado.ENVIADO:
        return None
    fecha_creacion = getattr(cotizacion, 'fecha_creacion', None)
    if fecha_creacion is None:
        return None
    expira = fecha_creacion + timedelta(hours=reserva_horas())
    if expira < timezone.now():
        return None
    return expira



def _filtro_reservas_abiertas():
    from preventa.models import Cotizacion

    return (
        Q(detalles_cotizacion__cotizacion__estado=Cotizacion.Estado.ENVIADO)
        & Q(
            detalles_cotizacion__cotizacion__fecha_creacion__gte=(
                _desde_reserva()
            )
        )
    )


def con_disponibilidad(queryset):
    return (
        queryset.annotate(
            unidades_reservadas=Coalesce(
                Sum(
                    'detalles_cotizacion__cantidad',
                    filter=_filtro_reservas_abiertas(),
                ),
                Value(0),
                output_field=IntegerField(),
            )
        )
        .annotate(
            unidades_libres=F('stock_fisico') - F('unidades_reservadas')
        )
        .annotate(
            estado_disponibilidad=Case(
                When(
                    Q(disponible=False) | Q(stock_fisico__lte=0),
                    then=Value(NO_DISPONIBLE),
                ),
                When(unidades_libres__lte=0, then=Value(CONSULTAR)),
                default=Value(DISPONIBLE),
                output_field=CharField(),
            )
        )
    )


def disponibles_para_cotizar(queryset):
    return con_disponibilidad(
        queryset.filter(disponible=True, stock_fisico__gt=0)
    ).filter(unidades_libres__gt=0)


def unidades_reservadas_por_producto(producto_ids):
    from preventa.models import Cotizacion, DetalleCotizacion

    producto_ids = list(producto_ids)
    if not producto_ids:
        return {}

    filas = (
        DetalleCotizacion.objects.filter(
            producto_id__in=producto_ids,
            cotizacion__estado=Cotizacion.Estado.ENVIADO,
            cotizacion__fecha_creacion__gte=_desde_reserva(),
        )
        .values('producto_id')
        .annotate(total=Sum('cantidad'))
    )
    return {fila['producto_id']: fila['total'] or 0 for fila in filas}
