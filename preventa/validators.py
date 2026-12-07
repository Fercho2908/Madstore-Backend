import re

from django.core.exceptions import ValidationError


TELEFONO_SEPARADORES = re.compile(r'[\s\-\.\(\)]+')
NOMBRE_PERSONA_RE = re.compile(
    r"^[A-Za-zÁÉÍÓÚáéíóúÑñÜü]+(?: [A-Za-zÁÉÍÓÚáéíóúÑñÜü]+)*$"
)


def normalizar_telefono(valor):
    if valor is None:
        return ''
    texto = str(valor).strip()
    if not texto:
        return ''
    if texto.startswith('+'):
        texto = texto[1:]
    texto = TELEFONO_SEPARADORES.sub('', texto)
    return texto


def validar_telefono(valor):
    if valor in (None, ''):
        return ''
    original = str(valor).strip()
    if not original:
        return ''
    if re.search(r'[^\d\s\-\.\(\)\+]', original):
        raise ValidationError(
            "El teléfono solo debe contener dígitos; se permite '+' al inicio."
        )
    texto = normalizar_telefono(original)
    if not texto or not texto.isdigit():
        raise ValidationError(
            "El teléfono solo debe contener dígitos; se permite '+' al inicio."
        )
    if len(texto) < 7 or len(texto) > 20:
        raise ValidationError(
            'El teléfono debe tener entre 7 y 20 dígitos.'
        )
    return texto


def validar_nombre_persona(valor, max_length=16):
    if valor is None:
        return ''
    texto = str(valor).strip()
    if not texto:
        return ''
    if len(texto) > max_length:
        raise ValidationError(
            f'Este campo debe tener como máximo {max_length} caracteres.'
        )
    if not NOMBRE_PERSONA_RE.match(texto):
        raise ValidationError(
            'El nombre solo debe contener letras, espacios y acentos/ñ.'
        )
    return texto
