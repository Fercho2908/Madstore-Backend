import re
import unicodedata

TIPOS_EQUIPO = ('auto', 'laptop', 'escritorio', 'componentes')


def _normalizar(texto):
    texto = unicodedata.normalize('NFKD', (texto or '').lower())
    texto = ''.join(ch for ch in texto if not unicodedata.combining(ch))
    return texto


def _contiene(texto_norm, palabras):
    for palabra in palabras:
        patron = r'\b' + re.escape(_normalizar(palabra)) + r'\b'
        if re.search(patron, texto_norm):
            return True
    return False


def inferir_tipo_equipo(*textos):
    texto_norm = _normalizar(' '.join(str(t or '') for t in textos))

    laptop = _contiene(texto_norm, [
        'laptop', 'laptops', 'portatil', 'portatiles', 'notebook', 'notebooks',
    ])
    escritorio = _contiene(texto_norm, [
        'pc de escritorio', 'computadora de escritorio', 'desktop', 'torre',
        'all in one', 'todo en uno', 'prearmada', 'prearmado',
        'lista para usar',
    ]) or bool(re.search(r'\bpc escritorio\b', texto_norm))
    # "pc" suelta: solo si no es laptop y no aparece en frases ambiguas comunes;
    # usamos word boundary para evitar "opcion".
    pc_suelta = bool(re.search(r'\bpc\b', texto_norm)) and not laptop
    if pc_suelta:
        escritorio = True

    componentes = _contiene(texto_norm, [
        'armar', 'arma', 'armado', 'componentes', 'piezas', 'parte por parte',
        'motherboard', 'tarjeta madre', 'placa madre', 'procesador', 'cpu',
        'gpu', 'tarjeta grafica', 'tarjeta de video', 'fuente de poder',
        'psu', 'gabinete', 'ram', 'memoria ram', 'ssd', 'nvme',
        'refrigeracion', 'cooler',
    ])

    explicito_componentes = _contiene(texto_norm, [
        'armar', 'arma', 'armado', 'componentes', 'piezas', 'parte por parte',
    ])
    prearmado = _contiene(texto_norm, [
        'prearmada', 'prearmado', 'armada de fabrica', 'armado de fabrica',
        'lista para usar',
    ])
    if prearmado and not _contiene(texto_norm, ['componentes', 'piezas', 'parte por parte']):
        explicito_componentes = False

    if laptop and not escritorio and not explicito_componentes:
        return 'laptop'
    if escritorio and not laptop and not explicito_componentes:
        return 'escritorio'
    if explicito_componentes and not laptop and not escritorio:
        return 'componentes'
    if laptop and explicito_componentes:
        # "armar"/"componentes para laptop" es raro; priorizar laptop salvo upgrade claro.
        return 'laptop'
    if escritorio and explicito_componentes:
        return 'componentes'
    if laptop:
        return 'laptop'
    if escritorio:
        return 'escritorio'
    if componentes:
        return 'componentes'
    return 'auto'


def resolver_tipo_equipo(tipo_equipo, *textos):
    valor = (tipo_equipo or 'auto').strip().lower()
    if valor not in TIPOS_EQUIPO:
        valor = 'auto'
    if valor == 'auto':
        return inferir_tipo_equipo(*textos)
    return valor
