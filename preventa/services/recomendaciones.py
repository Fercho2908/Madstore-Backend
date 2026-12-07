import json
import logging
import re
from collections import defaultdict
from functools import lru_cache

from django.conf import settings
from openai import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    OpenAI,
    RateLimitError,
)

from catalogo.models import Producto
from catalogo.services.disponibilidad import disponibles_para_cotizar

from .compatibilidad import tipo_componente, validar_compatibilidad
from .intencion_producto import resolver_tipo_equipo

logger = logging.getLogger(__name__)

TIPOS_OBLIGATORIOS = ('cpu', 'motherboard', 'ram', 'storage', 'psu', 'case')
TIPOS_PREFERENTES = ('cpu', 'motherboard', 'ram', 'storage', 'gpu', 'psu', 'case', 'cooler')
TIPOS_EQUIPO = ('laptop', 'escritorio')

USO_A_RENDIMIENTO = {
    'Gaming': 'gaming_1080p',
    'Diseño gráfico / Edición': 'creacion',
    'Oficina': 'productividad',
    'Streaming': 'gaming_1080p',
    'Estudios': 'productividad',
    'Hogar': 'productividad',
    'Desarrollo de software': 'productividad',
    'Otros': 'productividad',
}

ESQUEMA_RESPUESTA = {
    'type': 'object',
    'properties': {
        'seleccion': {
            'type': 'array',
            'items': {
                'type': 'object',
                'properties': {
                    'producto_id': {'type': 'integer'},
                    'cantidad': {'type': 'integer'},
                    'motivo': {'type': 'string'},
                },
                'required': ['producto_id', 'cantidad', 'motivo'],
                'additionalProperties': False,
            },
        },
        'explicacion': {'type': 'string'},
        'confianza': {
            'type': 'string',
            'enum': ['alta', 'media', 'baja'],
        },
        'advertencias': {
            'type': 'array',
            'items': {'type': 'string'},
        },
    },
    'required': ['seleccion', 'explicacion', 'confianza', 'advertencias'],
    'additionalProperties': False,
}


class RecomendacionError(Exception):
    pass


@lru_cache(maxsize=1)
def _get_client():
    if not settings.DEEPSEEK_API:
        raise RecomendacionError(
            'Falta DEEPSEEK_API para generar recomendaciones.'
        )
    return OpenAI(
        api_key=settings.DEEPSEEK_API,
        base_url=settings.DEEPSEEK_URL,
        timeout=settings.DEEPSEEK_TIMEOUT_S,
        max_retries=getattr(settings, 'DEEPSEEK_MAX_RETRIES', 0),
    )


def _spec(producto, clave, default=None):
    return (producto.especificaciones or {}).get(clave, default)


def _precio(producto):
    return float(producto.precio_usd)


def _score(producto, uso_pretendido):
    rendimiento = _spec(producto, 'rendimiento', {}) or {}
    clave = USO_A_RENDIMIENTO.get(uso_pretendido, 'productividad')
    return float(rendimiento.get(clave, 0) or 0)


SPECS_RELEVANTES = {
    'cpu': ('socket', 'graficos_integrados', 'tdp_w', 'rendimiento'),
    'motherboard': ('socket', 'tipo_memoria', 'slots_memoria', 'formato'),
    'ram': ('tipo_memoria', 'capacidad_gb', 'velocidad_mhz'),
    'storage': ('tipo_almacenamiento', 'capacidad_gb'),
    'gpu': ('pci_express', 'vram_gb', 'gpu_largo_mm', 'consumo_w', 'rendimiento'),
    'psu': ('potencia_w', 'certificacion'),
    'case': ('formatos_placa', 'gpu_largo_max_mm'),
    'cooler': ('altura_mm'),
}


def _specs_compactas(producto, tipo):
    specs = producto.especificaciones or {}
    claves = SPECS_RELEVANTES.get(tipo, ())
    if tipo in TIPOS_EQUIPO:
        claves = (
            'cpu', 'gpu', 'ram', 'almacenamiento', 'pantalla',
            'fuente_w', 'sistema_operativo', 'garantia_meses',
        )
    compactas = {}
    for clave in claves:
        valor = specs.get(clave)
        if valor is not None:
            compactas[clave] = valor
    if not compactas:
        for clave, valor in specs.items():
            if clave in ('tipo_componente', 'stock_fisico'):
                continue
            compactas[clave] = valor
    return compactas


def _candidatos_por_tipo():
    limite = max(5, int(settings.RECOMENDACION_CANDIDATOS_POR_CATEGORIA))
    productos = (
        disponibles_para_cotizar(Producto.objects.all())
        .select_related('categoria')
        .only(
            'id_producto',
            'nombre_producto',
            'precio_usd',
            'resumen',
            'especificaciones',
            'categoria__nombre',
            'stock_fisico',
        )
        .order_by('precio_usd', 'id_producto')
    )
    agrupados = defaultdict(list)
    for producto in productos:
        tipo = tipo_componente(producto)
        if tipo not in TIPOS_PREFERENTES:
            continue
        if len(agrupados[tipo]) >= limite:
            continue
        agrupados[tipo].append(producto)
        if all(len(agrupados[t]) >= limite for t in TIPOS_PREFERENTES):
            break
    return agrupados


def _tipo_equipo_producto(producto):
    return (producto.especificaciones or {}).get('tipo_equipo')


def _es_equipo_tipo(producto, tipo_equipo):
    if tipo_equipo == 'laptop':
        if (producto.especificaciones or {}).get('tipo_componente') == 'equipo':
            return (
                _tipo_equipo_producto(producto) == 'laptop'
                or 'laptop' in producto.categoria.nombre.lower()
                or 'portatil' in producto.nombre_producto.lower()
            )
        return 'laptop' in producto.categoria.nombre.lower()
    if tipo_equipo == 'escritorio':
        if (producto.especificaciones or {}).get('tipo_componente') == 'equipo':
            return (
                _tipo_equipo_producto(producto) == 'escritorio'
                or 'escritorio' in producto.categoria.nombre.lower()
                or 'desktop' in producto.categoria.nombre.lower()
            )
        return False
    return False


def _candidatos_por_equipo(tipo_equipo):
    limite = max(5, int(getattr(
        settings, 'RECOMENDACION_EQUIPOS_MAX_CANDIDATOS',
        settings.RECOMENDACION_CANDIDATOS_POR_CATEGORIA,
    )))
    productos = (
        disponibles_para_cotizar(Producto.objects.all())
        .select_related('categoria')
        .only(
            'id_producto', 'nombre_producto', 'precio_usd', 'resumen',
            'especificaciones', 'categoria__nombre', 'stock_fisico',
        )
        .order_by('precio_usd', 'id_producto')
    )
    return [p for p in productos if _es_equipo_tipo(p, tipo_equipo)][:limite]


def _serializar_candidatos_equipo(productos, presupuesto_max_usd=None):
    resultado = []
    presupuesto = (
        float(presupuesto_max_usd) if presupuesto_max_usd is not None else None
    )
    for producto in productos:
        resultado.append({
            'producto_id': producto.id_producto,
            'nombre': producto.nombre_producto,
            'categoria': producto.categoria.nombre,
            'precio_usd': str(producto.precio_usd),
            'resumen': producto.resumen or '',
            'especificaciones': _specs_compactas(
                producto, _tipo_equipo_producto(producto) or 'equipo'
            ),
        })
    if presupuesto is not None:
        resultado = sorted(
            resultado,
            key=lambda item: (
                float(item['precio_usd']) > presupuesto,
                float(item['precio_usd']),
            ),
        )
    return resultado


def _candidatos_otros():
    excluidos = set()
    for tipo in TIPOS_PREFERENTES:
        excluidos.update(p.id_producto for p in _candidatos_por_tipo().get(tipo, []))
    for tipo in TIPOS_EQUIPO:
        excluidos.update(p.id_producto for p in _candidatos_por_equipo(tipo))
    qs = (
        disponibles_para_cotizar(Producto.objects.all())
        .exclude(id_producto__in=excluidos)
        .select_related('categoria')
        .only(
            'id_producto', 'nombre_producto', 'precio_usd', 'resumen',
            'especificaciones', 'categoria__nombre', 'stock_fisico',
        )
        .order_by('precio_usd', 'id_producto')
    )
    limite = max(5, int(getattr(
        settings, 'RECOMENDACION_EQUIPOS_MAX_CANDIDATOS',
        settings.RECOMENDACION_CANDIDATOS_POR_CATEGORIA,
    )))
    return list(qs[:limite])


def _serializar_candidatos_auto(presupuesto_max_usd=None):
    agrupados = _candidatos_por_tipo()
    resultado = _serializar_candidatos(agrupados, presupuesto_max_usd)
    equipos = []
    for tipo in TIPOS_EQUIPO:
        equipos.extend(_serializar_candidatos_equipo(
            _candidatos_por_equipo(tipo), presupuesto_max_usd,
        ))
    resultado['equipos'] = equipos
    resultado['otros'] = [
        {
            'producto_id': producto.id_producto,
            'nombre': producto.nombre_producto,
            'categoria': producto.categoria.nombre,
            'precio_usd': str(producto.precio_usd),
            'resumen': producto.resumen or '',
            'especificaciones': _specs_compactas(producto, 'otro'),
        }
        for producto in _candidatos_otros()
    ]
    return resultado


def _productos_de_candidatos(candidatos):
    if isinstance(candidatos, dict):
        return [
            producto
            for productos in candidatos.values()
            for producto in productos
        ]
    return list(candidatos)


def _productos_auto():
    ids = set()
    for productos in _candidatos_por_tipo().values():
        ids.update(producto.id_producto for producto in productos)
    for tipo in TIPOS_EQUIPO:
        ids.update(producto.id_producto for producto in _candidatos_por_equipo(tipo))
    ids.update(producto.id_producto for producto in _candidatos_otros())
    return list(
        Producto.objects.filter(id_producto__in=ids)
        .select_related('categoria')
        .only(
            'id_producto', 'nombre_producto', 'precio_usd', 'resumen',
            'especificaciones', 'categoria__nombre', 'stock_fisico',
        )
    )



def _serializar_candidatos(agrupados, presupuesto_max_usd=None):
    limite = max(2, int(settings.RECOMENDACION_CANDIDATOS_POR_CATEGORIA))
    resultado = {}
    presupuesto = (
        float(presupuesto_max_usd) if presupuesto_max_usd is not None else None
    )
    for tipo in TIPOS_PREFERENTES:
        productos = list(agrupados.get(tipo, []))
        if presupuesto is not None:
            en_presupuesto = [p for p in productos if _precio(p) <= presupuesto]
            fuera_presupuesto = [p for p in productos if _precio(p) > presupuesto]
            productos = (en_presupuesto + fuera_presupuesto)[:limite]
        else:
            productos = productos[:limite]
        resultado[tipo] = [
            {
                'producto_id': producto.id_producto,
                'nombre': producto.nombre_producto,
                'precio_usd': str(producto.precio_usd),
                'especificaciones': _specs_compactas(producto, tipo),
            }
            for producto in productos
        ]
    return resultado


def _construir_prompt(
    uso_pretendido,
    presupuesto,
    preferencias,
    candidatos,
    notas='',
    feedback=None,
    compacto=False,
    tipo_equipo='componentes',
):
    limite_explicacion = 80 if compacto else 180
    limite_motivo = 45 if compacto else 80
    regla_advertencias = (
        '11. `explicacion`: máximo 80 caracteres. Cada `motivo`: máximo 45 caracteres. '
        '`advertencias`: deja [] salvo una limitación real.'
        if compacto
        else '11. `explicacion`: máximo 180 caracteres. Cada `motivo`: máximo 80 caracteres. '
        '`advertencias`: solo limitaciones reales.'
    )
    if tipo_equipo == 'auto':
        instrucciones = f"""
Eres un asesor técnico de Mad Store Gamer. Tienes disponibles componentes
para armar PC de escritorio, laptops, equipos de escritorio completos y otros
productos. Debes elegir la opción que mejor responda a la solicitud del
cliente usando EXCLUSIVAMENTE los producto_id de la lista.

Reglas obligatorias:
1. Si el cliente pidió laptop, elige solo laptops del bloque `equipos`.
2. Si pidió armar una PC o componentes, elige componentes de los bloques
   cpu, motherboard, ram, storage, gpu, psu, case/cooler y valida
   compatibilidad básica.
3. Si no especificó tipo, compara todas las opciones disponibles y elige
   la que mejor coincida con uso, notas, preferencias y presupuesto.
4. No mezcles equipos completos con componentes sueltos ni laptops con
   equipos de escritorio en la misma selección.
5. Usa solo producto_id que aparezcan en la lista; no inventes productos,
   precios, stock ni especificaciones.
6. No apliques descuentos ni cambies precios.
7. Respeta el presupuesto total cuando sea posible; si no alcanza, elige
   la alternativa más económica y explica la limitación.
8. No reveles cantidades exactas de stock.
9. Devuelve únicamente con un único objeto JSON válido. Sin markdown,
   sin fences, sin texto adicional.
{regla_advertencias}

Uso pretendido: {uso_pretendido}
Presupuesto máximo: {presupuesto if presupuesto is not None else 'no definido'} USD
Preferencias del cliente: {json.dumps(preferencias, ensure_ascii=False)}
Notas del cliente: {notas or '(sin notas)'}
Catálogo candidato: {json.dumps(candidatos, ensure_ascii=False)}
"""
        if feedback:
            instrucciones += (
                "\nCorrige estos errores de tu intento anterior: "
                f"{feedback}\n"
                "Si el error fue de formato o truncado, devuelve solo el objeto JSON válido, "
                f"con motivos <= {limite_motivo} y explicacion <= {limite_explicacion}.\n"
            )
        return instrucciones

    if tipo_equipo in TIPOS_EQUIPO:
        etiqueta = 'laptops' if tipo_equipo == 'laptop' else 'equipos de escritorio completos'
        instrucciones = f"""
Eres un asesor técnico de Mad Store Gamer. Debes recomendar {etiqueta}
disponibles usando EXCLUSIVAMENTE los productos de la lista.

Reglas obligatorias:
1. Usa solo producto_id que aparezcan en la lista.
2. No inventes productos, precios, stock ni especificaciones.
3. No apliques descuentos ni cambies precios.
4. Recomienda de 1 a 4 opciones completas del tipo solicitado; no mezcles
   componentes sueltos, laptops con equipos de escritorio ni otros tipos.
5. Respeta el presupuesto total cuando sea posible. Si no alcanza, elige
   la alternativa más económica y explica la limitación.
6. Prioriza la coincidencia con el uso pretendido, notas y preferencias.
7. No reveles cantidades exactas de stock.
8. Devuelve únicamente con un único objeto JSON válido. Sin markdown,
   sin fences, sin texto adicional.
{regla_advertencias}

Uso pretendido: {uso_pretendido}
Presupuesto máximo: {presupuesto if presupuesto is not None else 'no definido'} USD
Preferencias del cliente: {json.dumps(preferencias, ensure_ascii=False)}
Notas del cliente: {notas or '(sin notas)'}
Catálogo candidato: {json.dumps(candidatos, ensure_ascii=False)}
"""
        if feedback:
            instrucciones += (
                "\nCorrige estos errores de tu intento anterior: "
                f"{feedback}\n"
                "Si el error fue de formato o truncado, devuelve solo el objeto JSON válido, "
                f"con motivos <= {limite_motivo} y explicacion <= {limite_explicacion}.\n"
            )
        return instrucciones

    instrucciones = f"""
Eres un asesor técnico de Mad Store Gamer. Debes armar una configuración
de equipos de escritorio usando EXCLUSIVAMENTE los productos de la lista.

Reglas obligatorias:
1. Usa solo producto_id que aparezcan en la lista.
2. No inventes productos, precios, stock ni especificaciones.
3. No apliques descuentos ni cambies precios.
4. La configuración debe incluir CPU, tarjeta madre, RAM, almacenamiento,
   fuente y gabinete. Incluye GPU solo si el uso la requiere o si la CPU
   no tiene gráficos integrados.
5. Verifica socket, tipo de RAM, formato de placa/gabinete, largo de GPU,
   PCIe y vataje de la fuente.
6. Respeta el presupuesto total cuando sea posible. Si no alcanza, elige
   la alternativa compatible más económica y explica la limitación.
7. Para uso Oficina, Hogar o Estudios prioriza bajo consumo y precio.
8. Para Gaming, Diseño gráfico / Edición y Streaming prioriza rendimiento.
9. Devuelve una selección de 6 a 8 componentes como máximo, sin repetir
   producto_id.
10. Responde únicamente con un único objeto JSON válido. Sin markdown,
    sin fences, sin texto adicional.
{regla_advertencias}

Uso pretendido: {uso_pretendido}
Presupuesto máximo: {presupuesto if presupuesto is not None else 'no definido'} USD
Preferencias del cliente: {json.dumps(preferencias, ensure_ascii=False)}
Notas del cliente: {notas or '(sin notas)'}
Catálogo candidato: {json.dumps(candidatos, ensure_ascii=False)}
"""
    if feedback:
        instrucciones += (
            "\nCorrige estos errores de tu intento anterior: "
            f"{feedback}\n"
            "Si el error fue de formato o truncado, devuelve solo el objeto JSON válido, "
            f"con motivos <= {limite_motivo} y explicacion <= {limite_explicacion}.\n"
        )
    return instrucciones


def _extraer_objeto_json(texto):
    inicio = texto.find('{')
    if inicio == -1:
        return None
    profundidad = 0
    en_cadena = False
    escape = False
    for indice in range(inicio, len(texto)):
        caracter = texto[indice]
        if en_cadena:
            if escape:
                escape = False
            elif caracter == '\\':
                escape = True
            elif caracter == '"':
                en_cadena = False
            continue
        if caracter == '"':
            en_cadena = True
        elif caracter == '{':
            profundidad += 1
        elif caracter == '}':
            profundidad -= 1
            if profundidad == 0:
                return texto[inicio:indice + 1]
    return None


def _parsear_respuesta(texto):
    if not isinstance(texto, str):
        raise RecomendacionError(
            f'La IA no devolvió un JSON válido: tipo {type(texto).__name__}.'
        )
    limpio = texto.strip().lstrip('\ufeff')
    if not limpio:
        raise RecomendacionError('La IA no devolvió un JSON válido: respuesta vacía.')

    candidatos = [limpio]
    fence = re.search(r'```(?:json)?\s*(.*?)```', limpio, re.IGNORECASE | re.DOTALL)
    if fence:
        candidatos.insert(0, fence.group(1).strip())
    extraido = _extraer_objeto_json(limpio)
    if extraido:
        candidatos.append(extraido)

    ultimo_error = None
    vistos = set()
    for candidato in candidatos:
        if not candidato or candidato in vistos:
            continue
        vistos.add(candidato)
        try:
            data = json.loads(candidato)
        except (TypeError, ValueError) as exc:
            ultimo_error = exc
            continue
        if not isinstance(data, dict) or not isinstance(data.get('seleccion'), list):
            raise RecomendacionError('La IA devolvió una estructura inesperada.')
        return data

    snippet = limpio[:200].replace('\n', ' ')
    raise RecomendacionError(
        f'La IA no devolvió un JSON válido: {ultimo_error}. Inicio: {snippet!r}'
    )


def _validar_seleccion(data, candidatos, presupuesto, tipo_equipo='componentes'):
    por_id = {
        producto.id_producto: producto
        for producto in _productos_de_candidatos(candidatos)
    }
    seleccionados = []
    vistos = set()
    total = 0.0

    for item in data.get('seleccion', []):
        if not isinstance(item, dict):
            raise RecomendacionError('La selección contiene un ítem inválido.')
        producto_id = item.get('producto_id')
        if producto_id not in por_id:
            raise RecomendacionError(
                f'La IA seleccionó un producto no disponible: {producto_id}.'
            )
        if producto_id in vistos:
            raise RecomendacionError(
                f'La IA repitió el producto {producto_id}.'
            )
        try:
            cantidad = int(item.get('cantidad', 1))
        except (TypeError, ValueError) as exc:
            raise RecomendacionError('La cantidad es inválida.') from exc
        if cantidad < 1:
            raise RecomendacionError('La cantidad debe ser mayor o igual a 1.')
        producto = por_id[producto_id]
        stock = getattr(producto, 'stock_fisico', None)
        if stock is not None and cantidad > stock:
            raise RecomendacionError(
                f'Stock insuficiente para {producto.nombre_producto}: '
                f'disponible {stock}.'
            )
        total += _precio(producto) * cantidad
        vistos.add(producto_id)
        seleccionados.append({
            'producto': producto,
            'cantidad': cantidad,
            'motivo': str(item.get('motivo', '')).strip(),
        })

    if not seleccionados:
        raise RecomendacionError('La IA no seleccionó productos.')

    productos = [item['producto'] for item in seleccionados]
    equipos = [_tipo_equipo_producto(producto) for producto in productos]
    tipos_equipo = {tipo for tipo in equipos if tipo}

    if tipo_equipo == 'auto':
        if tipos_equipo:
            if len(tipos_equipo) != 1:
                raise RecomendacionError(
                    'No se pueden mezclar laptops con equipos de escritorio.'
                )
            tipo_resuelto = next(iter(tipos_equipo))
        elif all(tipo_componente(p) in TIPOS_PREFERENTES for p in productos):
            tipo_resuelto = 'componentes'
        else:
            if any(tipo_componente(p) for p in productos):
                raise RecomendacionError(
                    'No se pueden mezclar equipos/productos con componentes sueltos.'
                )
            tipo_resuelto = 'otro'
    else:
        tipo_resuelto = tipo_equipo

    if tipo_resuelto in TIPOS_EQUIPO:
        for producto in productos:
            if not _es_equipo_tipo(producto, tipo_resuelto):
                raise RecomendacionError(
                    f'La IA seleccionó un producto que no es {tipo_resuelto}: '
                    f'{producto.nombre_producto}.'
                )
        compatibilidad = {
            'compatible': True,
            'errores': [],
            'advertencias': [
                'Disponibilidad final sujeta a verificación con un asesor.'
            ],
        }
    elif tipo_resuelto == 'componentes':
        tipos = {tipo_componente(producto) for producto in productos}
        faltantes = [tipo for tipo in TIPOS_OBLIGATORIOS if tipo not in tipos]
        if faltantes:
            raise RecomendacionError(
                'Faltan componentes obligatorios: ' + ', '.join(faltantes)
            )
        compatibilidad = validar_compatibilidad(productos)
        if not compatibilidad['compatible']:
            raise RecomendacionError(
                'La configuración es incompatible: '
                + ' '.join(compatibilidad['errores'])
            )
    else:
        compatibilidad = {
            'compatible': True,
            'errores': [],
            'advertencias': [
                'Disponibilidad final sujeta a verificación con un asesor.'
            ],
        }

    if presupuesto is not None and total > float(presupuesto) + 0.01:
        raise RecomendacionError(
            f'La selección total {total:.2f} USD supera el presupuesto '
            f'de {float(presupuesto):.2f} USD.'
        )

    return seleccionados, total, compatibilidad, tipo_resuelto


def recomendar(
    *,
    uso_pretendido,
    presupuesto_max_usd=None,
    preferencias=None,
    notas='',
    tipo_equipo='auto',
):
    preferencias = preferencias or {}
    tipo_equipo = resolver_tipo_equipo(tipo_equipo, notas, preferencias)
    es_equipo = tipo_equipo in TIPOS_EQUIPO
    modo_auto = tipo_equipo == 'auto'
    if es_equipo:
        candidatos_equipo = _candidatos_por_equipo(tipo_equipo)
        if not candidatos_equipo:
            raise RecomendacionError(
                f'No hay {tipo_equipo} disponibles en el catálogo.'
            )
        candidatos_base = _serializar_candidatos_equipo(
            candidatos_equipo, presupuesto_max_usd
        )
        fuente_validacion = candidatos_equipo
    elif modo_auto:
        candidatos_base = _serializar_candidatos_auto(presupuesto_max_usd)
        fuente_validacion = _productos_auto()
        if not fuente_validacion:
            raise RecomendacionError('No hay productos disponibles en el catálogo.')
    else:
        agrupados = _candidatos_por_tipo()
        if not agrupados.get('cpu'):
            raise RecomendacionError('No hay productos disponibles en el catálogo.')
        candidatos_base = _serializar_candidatos(agrupados, presupuesto_max_usd)
        fuente_validacion = agrupados

    ultimo_error = None
    data = None
    intentos = 0
    max_tokens_base = getattr(
        settings, 'RECOMENDACION_MAX_TOKENS', settings.DEEPSEEK_MAX_TOKENS
    )
    for intento in range(1, settings.RECOMENDACION_MAX_INTENTOS + 1):
        intentos = intento
        compacto = intento > 1 and bool(
            ultimo_error and (
                'finish_reason=length' in ultimo_error
                or 'vacía' in ultimo_error
                or 'JSON válido' in ultimo_error
            )
        )
        limite_candidatos = max(
            2, settings.RECOMENDACION_CANDIDATOS_POR_CATEGORIA - (1 if compacto else 0)
        )
        if es_equipo:
            candidatos = candidatos_base[:limite_candidatos]
        elif modo_auto:
            limite_auto = max(
                (
                    max(len(productos) for productos in candidatos_base.values())
                    if candidatos_base else 0
                ),
                getattr(
                    settings, 'RECOMENDACION_EQUIPOS_MAX_CANDIDATOS', 10
                ),
            ) - (1 if compacto else 0)
            candidatos = {
                tipo: productos[:limite_auto]
                for tipo, productos in candidatos_base.items()
            }
        else:
            candidatos = {
                tipo: productos[:limite_candidatos]
                for tipo, productos in candidatos_base.items()
            }
        prompt = _construir_prompt(
            uso_pretendido,
            presupuesto_max_usd,
            preferencias,
            candidatos,
            notas=notas,
            feedback=ultimo_error,
            compacto=compacto,
            tipo_equipo=tipo_equipo,
        )
        max_tokens = min(max_tokens_base + (1200 if compacto else 0), 4500)
        try:
            client = _get_client()
            esquema = json.dumps(ESQUEMA_RESPUESTA, ensure_ascii=False)
            response = client.chat.completions.create(
                model=settings.DEEPSEEK_MODEL,
                messages=[
                    {
                        'role': 'system',
                        'content': (
                            'Eres un asesor técnico. Responde solo con un único '
                            'objeto JSON válido, sin markdown ni texto adicional, '
                            f'que cumpla este esquema: {esquema}'
                        ),
                    },
                    {'role': 'user', 'content': prompt},
                ],
                temperature=getattr(settings, 'RECOMENDACION_TEMPERATURE', 0.2),
                max_tokens=max_tokens,
                response_format={'type': 'json_object'},
            )
            texto = ''
            finish_reason = ''
            reasoning_len = 0
            if response.choices:
                choice = response.choices[0]
                contenido = choice.message.content
                texto = contenido.strip() if isinstance(contenido, str) else ''
                finish_reason = getattr(choice, 'finish_reason', '') or ''
                reasoning = getattr(choice.message, 'reasoning_content', None)
                if isinstance(reasoning, str):
                    reasoning_len = len(reasoning)
            if not texto:
                raise RecomendacionError(
                    f'La IA devolvió una respuesta vacía (finish_reason={finish_reason}, reasoning_len={reasoning_len}).'
                )
            data = _parsear_respuesta(texto)
            seleccion, total, compatibilidad, tipo_resuelto = _validar_seleccion(
                data,
                fuente_validacion,
                presupuesto_max_usd,
                tipo_equipo=tipo_equipo,
            )
            return {
                'seleccion': seleccion,
                'total': total,
                'compatibilidad': compatibilidad,
                'explicacion': str(data.get('explicacion', '')).strip(),
                'confianza': data.get('confianza', 'media'),
                'advertencias': [
                    str(a) for a in data.get('advertencias', []) if a
                ],
                'origen': 'IA',
                'modelo': settings.DEEPSEEK_MODEL,
                'prompt_version': settings.RECOMENDACION_PROMPT_VERSION,
                'intentos': intentos,
                'fallback': False,
                'tipo_equipo': tipo_resuelto,
            }
        except (APITimeoutError, APIConnectionError, RateLimitError) as exc:
            ultimo_error = f'{type(exc).__name__}: {exc}'
            logger.warning(
                'Recomendación IA falló por error transitorio en intento %s/%s: %s',
                intento,
                settings.RECOMENDACION_MAX_INTENTOS,
                ultimo_error,
            )
        except APIStatusError as exc:
            ultimo_error = f'APIStatusError {exc.status_code}: {exc}'
            logger.warning(
                'Recomendación IA falló por estado API en intento %s/%s: %s',
                intento,
                settings.RECOMENDACION_MAX_INTENTOS,
                ultimo_error,
            )
            if exc.status_code < 500 and exc.status_code != 429:
                break
        except Exception as exc:
            ultimo_error = str(exc)
            finish_reason = locals().get('finish_reason', '')
            texto_respuesta = locals().get('texto', '') or ''
            max_tokens_usados = locals().get('max_tokens', '')
            candidatos_usados = locals().get('candidatos', {})
            if finish_reason == 'length' or 'vacía' in ultimo_error or 'JSON válido' in ultimo_error:
                ultimo_error += (
                    f' (finish_reason={finish_reason}, '
                    f'len={len(texto_respuesta)}, '
                    f'max_tokens={max_tokens_usados})'
                )
            if 'JSON válido' in ultimo_error or 'vacía' in ultimo_error:
                ultimo_error += ' Responde solo con el objeto JSON, sin markdown.'
            logger.warning(
                'Recomendación IA falló en intento %s/%s: %s (finish_reason=%s, len=%s, max_tokens=%s, candidatos=%s)',
                intento,
                settings.RECOMENDACION_MAX_INTENTOS,
                ultimo_error,
                finish_reason,
                len(texto_respuesta),
                max_tokens_usados,
                (
                    len(candidatos_usados)
                    if isinstance(candidatos_usados, list)
                    else sum(len(v) for v in candidatos_usados.values())
                ),
            )

    raise RecomendacionError(
        f'No se pudo generar una recomendación con IA tras {intentos} '
        f'intentos: {ultimo_error}'
    )


def resultado_a_respuesta(resultado):
    tipo_equipo = resultado.get('tipo_equipo', 'componentes')
    items = []
    for item in resultado['seleccion']:
        producto = item['producto']
        tipo = tipo_componente(producto)
        if tipo_equipo in TIPOS_EQUIPO:
            tipo = 'equipo'
        elif tipo is None:
            tipo = 'otro'
        items.append({
            'producto_id': producto.id_producto,
            'nombre': producto.nombre_producto,
            'categoria': producto.categoria.nombre,
            'tipo': tipo,
            'precio_usd': str(producto.precio_usd),
            'cantidad': item['cantidad'],
            'motivo': item['motivo'],
        })
    return {
        'componentes': items,
        'tipo_equipo': tipo_equipo,
        'total_usd': f"{resultado['total']:.2f}",
        'moneda': 'USD',
        'compatible': resultado['compatibilidad']['compatible'],
        'errores': resultado['compatibilidad']['errores'],
        'advertencias': resultado['compatibilidad']['advertencias']
        + resultado['advertencias'],
        'explicacion': resultado['explicacion'],
        'confianza': resultado['confianza'],
        'origen': resultado['origen'],
        'modelo_ia': resultado['modelo'],
        'prompt_version': resultado['prompt_version'],
        'intentos_ia': resultado['intentos'],
        'fallback': resultado['fallback'],
    }
