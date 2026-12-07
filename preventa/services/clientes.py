import re

from preventa.models import Cliente
from usuarios.roles import Rol, rol_de

from ..validators import validar_nombre_persona


def _nombre_interno(user):
    candidatos = [
        (user.get_full_name() or '').strip(),
        (getattr(user, 'first_name', '') or '').strip(),
        (getattr(user, 'username', '') or '').strip(),
    ]
    for candidato in candidatos:
        if not candidato:
            continue
        try:
            return validar_nombre_persona(candidato)
        except Exception:
            saneado = re.sub(
                r'[^A-Za-zÁÉÍÓÚáéíóúÑñÜü\s]',
                ' ',
                candidato,
            )
            saneado = ' '.join(saneado.split())
            if saneado:
                try:
                    return validar_nombre_persona(saneado)
                except Exception:
                    continue
    return 'Usuario Interno'


def cliente_para_chat(user):
    cliente = getattr(user, 'cliente', None)
    if cliente is not None:
        return cliente

    if rol_de(user) not in Rol.INTERNOS:
        return None

    cliente, _ = Cliente.objects.get_or_create(
        usuario=user,
        defaults={'nombre': _nombre_interno(user)},
    )
    return cliente
