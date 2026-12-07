import logging
from urllib.parse import urlencode

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import signing
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone

from ..models import PerfilUsuario

logger = logging.getLogger(__name__)

SALT = 'email-verify-v1'


class VerificacionInvalida(Exception):
    pass


def construir_token(user):
    return signing.dumps(
        {'uid': user.pk, 'email': user.email},
        salt=SALT,
    )


def construir_url(user, request=None):
    token = construir_token(user)
    path = f"{reverse('verificar_email')}?{urlencode({'token': token})}"
    if settings.BACKEND_PUBLIC_URL:
        return f'{settings.BACKEND_PUBLIC_URL}{path}'
    if request is not None:
        return request.build_absolute_uri(path)
    return path


def esta_verificado(user):
    if user is None or not getattr(user, 'is_authenticated', False):
        return False
    try:
        return user.perfil.email_verificado
    except PerfilUsuario.DoesNotExist:
        return False


def enviar_verificacion(user, request=None):
    if not user.email:
        logger.warning('Usuario %s sin correo; no se envía verificación.', user.pk)
        return False

    contexto = {
        'nombre': user.first_name or user.get_username(),
        'email': user.email,
        'url': construir_url(user, request=request),
        'horas': settings.EMAIL_VERIFICATION_MAX_AGE_HOURS,
    }
    asunto = 'Verifica tu correo - Mad Store Gamer'
    mensaje = render_to_string('usuarios/verificacion_email.txt', contexto)
    html = render_to_string('usuarios/verificacion_email.html', contexto)
    remitente = settings.RESEND_FROM_EMAIL or settings.DEFAULT_FROM_EMAIL

    try:
        send_mail(
            asunto,
            mensaje,
            remitente,
            [user.email],
            html_message=html,
            fail_silently=False,
            using='default',
        )
    except Exception:
        logger.exception(
            'No se pudo enviar el correo de verificación a %s.', user.email
        )
        return False

    return True


def verificar_token(token):
    max_age = settings.EMAIL_VERIFICATION_MAX_AGE_HOURS * 3600
    try:
        data = signing.loads(token, salt=SALT, max_age=max_age)
    except signing.BadSignature as exc:
        raise VerificacionInvalida(
            'El enlace de verificación es inválido o expiró.'
        ) from exc

    uid = data.get('uid')
    email = data.get('email')
    if not uid or not email:
        raise VerificacionInvalida('El enlace de verificación es inválido.')

    User = get_user_model()
    user = User.objects.filter(pk=uid).first()
    if user is None:
        raise VerificacionInvalida('La cuenta no existe.')

    if (user.email or '').lower() != email.lower():
        raise VerificacionInvalida(
            'El correo de la cuenta cambió; solicita un nuevo enlace.'
        )

    perfil, _ = PerfilUsuario.objects.get_or_create(usuario=user)
    if not perfil.email_verificado:
        perfil.email_verificado = True
        perfil.email_verificado_en = timezone.now()
        perfil.save(update_fields=['email_verificado', 'email_verificado_en'])

    return user


def reiniciar_verificacion(user):
    perfil, _ = PerfilUsuario.objects.get_or_create(usuario=user)
    if perfil.email_verificado or perfil.email_verificado_en:
        perfil.email_verificado = False
        perfil.email_verificado_en = None
        perfil.save(update_fields=['email_verificado', 'email_verificado_en'])
    return perfil
