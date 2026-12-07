import uuid
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from catalogo.models import Producto
from catalogo.services.disponibilidad import unidades_reservadas_por_producto

from ..models import (
    Cotizacion,
    DetalleCotizacion,
    InteraccionPreventa,
    SesionChatResumen,
)
from .eventos import marcar_sesion_con_cotizacion, registrar_consultas_cotizacion


class CotizacionError(Exception):
    def __init__(self, mensaje, detalles=None):
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.detalles = detalles or {}


def _normalizar_items(items):
    normalizados = []
    vistos = set()
    for item in items:
        producto_id = item.get('producto_id') or item.get('id_producto')
        if not producto_id:
            raise CotizacionError('Cada ítem debe incluir producto_id.')
        try:
            producto_id = int(producto_id)
            cantidad = int(item.get('cantidad', 1))
        except (TypeError, ValueError) as exc:
            raise CotizacionError(
                'La cantidad y el producto deben ser valores numéricos.'
            ) from exc
        if cantidad < 1:
            raise CotizacionError('La cantidad debe ser mayor o igual a 1.')
        if producto_id in vistos:
            raise CotizacionError(
                'No se puede repetir el mismo producto en una cotización.'
            )
        vistos.add(producto_id)
        normalizados.append({
            'producto_id': producto_id,
            'cantidad': cantidad,
        })
    if not normalizados:
        raise CotizacionError('La cotización debe incluir al menos un producto.')
    return normalizados


def _crear_interaccion_sintetica(
    cliente,
    pregunta,
    respuesta,
    metadata=None,
    sesion_id=None,
    numero_pregunta=1,
):
    return InteraccionPreventa.objects.create(
        cliente=cliente,
        pregunta_usuario=pregunta,
        respuesta_ia=respuesta,
        sesion_id=sesion_id or uuid.uuid4(),
        numero_pregunta=numero_pregunta,
        metadata=metadata or {},
    )


@transaction.atomic
def crear_cotizacion(
    *,
    cliente,
    uso_pretendido,
    items,
    interaccion=None,
    presupuesto_max_usd=None,
    notas='',
    origen_recomendacion=Cotizacion.OrigenRecomendacion.MANUAL,
    modelo_ia='',
    prompt_version='',
    intentos_ia=0,
    recomendacion_metadata=None,
):
    items = _normalizar_items(items)
    productos = {
        producto.id_producto: producto
        for producto in Producto.objects.select_for_update()
        .filter(id_producto__in=[item['producto_id'] for item in items])
        .select_related('categoria')
    }

    detalles = []
    total = Decimal('0.00')
    reservadas = unidades_reservadas_por_producto(productos.keys())
    for item in items:
        producto = productos.get(item['producto_id'])
        if producto is None:
            raise CotizacionError(
                f'El producto {item["producto_id"]} no existe.'
            )
        if not producto.disponible or producto.stock_fisico <= 0:
            raise CotizacionError(
                f'El producto {producto.nombre_producto} no está disponible.'
            )
        libres = producto.stock_fisico - reservadas.get(
            producto.id_producto, 0
        )
        if libres < item['cantidad']:
            raise CotizacionError(
                f'No hay stock libre suficiente para '
                f'{producto.nombre_producto}: disponibles {libres} '
                f'(total {producto.stock_fisico}, '
                f'apartadas {reservadas.get(producto.id_producto, 0)}).'
            )
        precio = producto.precio_usd
        total += precio * item['cantidad']
        detalles.append((producto, item['cantidad'], precio))

    if presupuesto_max_usd is not None:
        presupuesto = Decimal(str(presupuesto_max_usd))
        if presupuesto < 0:
            raise CotizacionError('El presupuesto no puede ser negativo.')
        if total > presupuesto:
            raise CotizacionError(
                f'El total {total} USD supera el presupuesto '
                f'de {presupuesto} USD.'
            )

    if interaccion is None:
        nombres = ', '.join(producto.nombre_producto for producto, _, _ in detalles)
        interaccion = _crear_interaccion_sintetica(
            cliente,
            pregunta='Recomendación de equipos para preventa.',
            respuesta=f'Configuración propuesta: {nombres}.',
            metadata={
                'origen': 'cotizacion_directa',
                'productos': [p.id_producto for p, _, _ in detalles],
                'uso_pretendido': uso_pretendido,
            },
        )
    elif interaccion.cliente_id != cliente.id_cliente:
        raise CotizacionError(
            'La interacción no pertenece al cliente de la cotización.'
        )

    cotizacion = Cotizacion.objects.create(
        interaccion=interaccion,
        cliente=cliente,
        monto_total_usd=total,
        uso_pretendido=uso_pretendido,
        presupuesto_max_usd=presupuesto_max_usd,
        notas=notas,
        origen_recomendacion=origen_recomendacion,
        modelo_ia=modelo_ia,
        prompt_version=prompt_version,
        intentos_ia=intentos_ia,
        recomendacion_metadata=recomendacion_metadata or {},
    )

    detalles_creados = DetalleCotizacion.objects.bulk_create([
        DetalleCotizacion(
            cotizacion=cotizacion,
            producto=producto,
            cantidad=cantidad,
            precio_unitario_usd=precio,
        )
        for producto, cantidad, precio in detalles
    ])
    for detalle in detalles_creados:
        # bulk_create no preserva relaciones cargadas; garantizamos producto.
        detalle.producto = next(
            p for p, _, _ in detalles if p.id_producto == detalle.producto_id
        )
    registrar_consultas_cotizacion(interaccion, detalles_creados)
    marcar_sesion_con_cotizacion(interaccion)

    return cotizacion


@transaction.atomic
def convertir_cotizacion(cotizacion, usuario):
    """Cierra la venta: descuenta stock físico y marca compra finalizada.

    La reserva de la cotización (estado Enviado) se libera al salir de ese
    estado; el stock físico solo se consume aquí.
    """
    cotizacion = Cotizacion.objects.select_for_update().get(
        pk=cotizacion.pk
    )
    if cotizacion.estado != Cotizacion.Estado.ENVIADO:
        raise CotizacionError(
            'Solo se puede finalizar la compra de una cotización Enviada.'
        )

    detalles = list(
        DetalleCotizacion.objects.filter(cotizacion=cotizacion)
        .select_related('producto')
    )
    if not detalles:
        raise CotizacionError('La cotización no tiene productos.')

    productos = {
        producto.id_producto: producto
        for producto in Producto.objects.select_for_update()
        .filter(
            id_producto__in=[detalle.producto_id for detalle in detalles]
        )
        .order_by('id_producto')
    }

    for detalle in sorted(detalles, key=lambda d: d.producto_id):
        producto = productos[detalle.producto_id]
        if not producto.disponible:
            raise CotizacionError(
                f'El producto {producto.nombre_producto} ya no está '
                'disponible.'
            )
        if producto.stock_fisico < detalle.cantidad:
            raise CotizacionError(
                f'Stock insuficiente para {producto.nombre_producto}: '
                f'disponible {producto.stock_fisico}, '
                f'solicitado {detalle.cantidad}.'
            )
        producto.stock_fisico -= detalle.cantidad
        producto.disponible = producto.stock_fisico > 0
        producto.save(update_fields=['stock_fisico', 'disponible'])

    cotizacion.estado = Cotizacion.Estado.COMPRA_FINALIZADA
    cotizacion.stock_descontado = True
    cotizacion.fecha_conversion = timezone.now()
    cotizacion.convertida_por = usuario
    cotizacion.save(update_fields=[
        'estado',
        'stock_descontado',
        'fecha_conversion',
        'convertida_por',
    ])
    return cotizacion


@transaction.atomic
def revertir_cotizacion(cotizacion, usuario, motivo):
    """Devolución de una compra finalizada: repone el stock físico."""
    if not motivo or not motivo.strip():
        raise CotizacionError('El motivo de la devolución es obligatorio.')

    cotizacion = Cotizacion.objects.select_for_update().get(
        pk=cotizacion.pk
    )
    if cotizacion.estado != Cotizacion.Estado.COMPRA_FINALIZADA:
        raise CotizacionError(
            'Solo se puede registrar una devolución de una compra finalizada.'
        )
    if not cotizacion.stock_descontado:
        raise CotizacionError(
            'La cotización no tiene stock descontado para reponer.'
        )

    detalles = list(DetalleCotizacion.objects.filter(cotizacion=cotizacion))
    productos = {
        producto.id_producto: producto
        for producto in Producto.objects.select_for_update()
        .filter(
            id_producto__in=[detalle.producto_id for detalle in detalles]
        )
        .order_by('id_producto')
    }

    for detalle in sorted(detalles, key=lambda d: d.producto_id):
        producto = productos[detalle.producto_id]
        producto.stock_fisico += detalle.cantidad
        producto.disponible = producto.stock_fisico > 0
        producto.save(update_fields=['stock_fisico', 'disponible'])

    cotizacion.estado = Cotizacion.Estado.DEVOLUCION
    cotizacion.stock_descontado = False
    cotizacion.fecha_reversion = timezone.now()
    cotizacion.revertida_por = usuario
    cotizacion.motivo_reversion = motivo.strip()
    cotizacion.save(update_fields=[
        'estado',
        'stock_descontado',
        'fecha_reversion',
        'revertida_por',
        'motivo_reversion',
    ])
    return cotizacion


@transaction.atomic
def cancelar_cotizacion(cotizacion, usuario):
    """Cancela una cotización enviada: estado terminal, libera la reserva.

    No toca el stock físico (nunca se descontó). Las devoluciones de compras
    ya finalizadas se gestionan con ``revertir_cotizacion``.
    """
    cotizacion = Cotizacion.objects.select_for_update().get(pk=cotizacion.pk)
    if cotizacion.estado != Cotizacion.Estado.ENVIADO:
        raise CotizacionError(
            'Solo se puede cancelar una cotización en estado Enviado.'
        )

    es_cliente = (
        cotizacion.cliente.usuario_id is not None
        and cotizacion.cliente.usuario_id == usuario.pk
    )
    cotizacion.estado = Cotizacion.Estado.CANCELADA
    cotizacion.fecha_reversion = timezone.now()
    cotizacion.revertida_por = usuario
    cotizacion.motivo_reversion = (
        'Cancelada por el cliente.' if es_cliente else 'Cancelada por el equipo.'
    )
    cotizacion.save(update_fields=[
        'estado',
        'fecha_reversion',
        'revertida_por',
        'motivo_reversion',
    ])
    return cotizacion
