import re

_SEPARADOR = re.compile(r'^([-*_]\s*){3,}$')
_ENCABEZADO = re.compile(r'^#{1,6}\s+(.*)$')
_VIÑETA = re.compile(r'^(?:[-*•]|\d+[.)])\s+(.*)$')
_ENLACE = re.compile(r'\[([^\]]+)\]\([^)]*\)')
_NEGRITA = re.compile(r'\*{1,3}([^*\n]+)\*{1,3}')
_NEGRITA_GUION = re.compile(r'__([^_\n]+)__')
_TACHADO = re.compile(r'~~([^~\n]+)~~')
_CODIGO = re.compile(r'`([^`\n]*)`')


def _limpiar_linea(linea):
    linea = _ENLACE.sub(r'\1', linea)
    linea = _NEGRITA.sub(r'\1', linea)
    linea = _NEGRITA_GUION.sub(r'\1', linea)
    linea = _TACHADO.sub(r'\1', linea)
    linea = _CODIGO.sub(r'\1', linea)
    return re.sub(r'[ \t]{2,}', ' ', linea).rstrip()


def normalizar_markdown(texto):
    if not texto:
        return texto or ''

    lineas = []
    for linea in texto.splitlines():
        s = linea.strip()
        if _SEPARADOR.match(s):
            continue
        encabezado = _ENCABEZADO.match(s)
        if encabezado:
            s = encabezado.group(1).strip()
        else:
            viñeta = _VIÑETA.match(s)
            if viñeta:
                s = f'• {viñeta.group(1).strip()}'
        lineas.append(_limpiar_linea(s))

    texto = '\n'.join(lineas)
    texto = re.sub(r'\n{3,}', '\n\n', texto)
    return texto.strip()
