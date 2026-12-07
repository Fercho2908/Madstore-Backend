from urllib.parse import quote

from django.conf import settings

from .whatsapp_tracking import sign_tracking_payload, tracking_redirect_path


def _numero_whatsapp():
    return ''.join(ch for ch in settings.WHATSAPP_NUMBER if ch.isdigit())


def whatsapp_mensaje_url(mensaje):
    return f'https://wa.me/{_numero_whatsapp()}?text={quote(mensaje)}'


def mensaje_cotizacion(cotizacion):
    detalles = cotizacion.detalles.all()
    lineas = [
        f'Hola, quiero información sobre la cotización #{cotizacion.id_cotizacion}.',
        f'Total: ${cotizacion.monto_total_usd} USD',
        '',
    ]
    for detalle in detalles:
        lineas.append(
            f'- {detalle.cantidad} x {detalle.producto.nombre_producto} '
            f'(${detalle.precio_unitario_usd} USD)'
        )
    if cotizacion.notas:
        lineas.extend(['', f'Notas: {cotizacion.notas}'])
    return '\n'.join(lineas)


def whatsapp_url(cotizacion, request=None, origen='cotizacion'):
    mensaje = mensaje_cotizacion(cotizacion)
    payload = {
        'o': origen,
        'c': cotizacion.id_cotizacion,
        'cl': cotizacion.cliente_id,
        's': str(cotizacion.interaccion.sesion_id),
        'i': cotizacion.interaccion_id,
    }
    token = sign_tracking_payload(payload)
    path = tracking_redirect_path(token)
    if request is not None:
        return request.build_absolute_uri(path)
    base = getattr(settings, 'BACKEND_PUBLIC_URL', '').rstrip('/')
    return f'{base}{path}' if base else whatsapp_mensaje_url(mensaje)
