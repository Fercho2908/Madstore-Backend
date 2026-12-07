from django.conf import settings
from django.core import signing

from ..models import ClickWhatsApp, Cotizacion, InteraccionPreventa

SALT = 'whatsapp-click-v1'


def _numero_whatsapp():
    return ''.join(ch for ch in settings.WHATSAPP_NUMBER if ch.isdigit())


def build_wa_me_url(mensaje):
    from urllib.parse import quote

    return f'https://wa.me/{_numero_whatsapp()}?text={quote(mensaje)}'


def build_tracking_payload(*, origen, interaccion=None, cotizacion=None, cliente=None, sesion_id=None):
    payload = {'o': origen}
    if interaccion is not None:
        payload['i'] = interaccion.id_interaccion
    if cotizacion is not None:
        payload['c'] = cotizacion.id_cotizacion
    if cliente is not None:
        payload['cl'] = cliente.id_cliente
    if sesion_id:
        payload['s'] = str(sesion_id)
    return payload


def sign_tracking_payload(payload):
    return signing.dumps(payload, salt=SALT)


def unsign_tracking_token(token):
    return signing.loads(token, salt=SALT, max_age=60 * 60 * 24 * 30)


def registrar_click(payload):
    interaccion = None
    cotizacion = None
    cliente = None
    if payload.get('i'):
        interaccion = InteraccionPreventa.objects.filter(
            id_interaccion=payload['i']
        ).first()
    if payload.get('c'):
        cotizacion = Cotizacion.objects.filter(
            id_cotizacion=payload['c']
        ).first()
    if payload.get('cl'):
        from ..models import Cliente

        cliente = Cliente.objects.filter(id_cliente=payload['cl']).first()
    if cliente is None and interaccion is not None:
        cliente = interaccion.cliente
    if cliente is None and cotizacion is not None:
        cliente = cotizacion.cliente
    sesion_id = payload.get('s') or (
        str(interaccion.sesion_id) if interaccion else None
    )

    ClickWhatsApp.objects.create(
        origen=payload.get('o') or ClickWhatsApp.Origen.DESCONOCIDO,
        interaccion=interaccion,
        cotizacion=cotizacion,
        cliente=cliente,
        sesion_id=sesion_id,
        metadata={'payload': payload},
    )


def tracking_redirect_path(token):
    from urllib.parse import quote

    return f'/api/preventa/whatsapp/click/?t={quote(token)}'


def whatsapp_url_for_chat(*, request, mensaje, origen='chat', interaccion=None, cotizacion=None, cliente=None, sesion_id=None):
    payload = build_tracking_payload(
        origen=origen,
        interaccion=interaccion,
        cotizacion=cotizacion,
        cliente=cliente,
        sesion_id=sesion_id,
    )
    token = sign_tracking_payload(payload)
    path = tracking_redirect_path(token)
    if request is not None:
        return request.build_absolute_uri(path)
    base = getattr(settings, 'BACKEND_PUBLIC_URL', '').rstrip('/')
    return f'{base}{path}' if base else path
