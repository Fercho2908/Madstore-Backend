from django.db import transaction
from django.utils import timezone

from catalogo.models import Categoria

from ..models import (
    ConsultaProducto,
    DemandaInsatisfecha,
    SesionChatResumen,
)


def registrar_eventos_chat(*, interaccion, pregunta, consulta_catalogo, demanda, uso_pretendido=''):
    metadata = interaccion.metadata or {}
    _actualizar_resumen_sesion(interaccion, uso_pretendido=uso_pretendido)

    productos_catalogo = metadata.get('productos_catalogo') or []
    seleccion = metadata.get('seleccion') or []
    _registrar_consultas_producto(
        interaccion,
        productos_catalogo,
        ConsultaProducto.TipoEvento.CATALOGO_CONTEXTO,
    )
    _registrar_consultas_producto(
        interaccion,
        seleccion,
        ConsultaProducto.TipoEvento.RECOMENDACION,
    )
    _registrar_demanda(interaccion, pregunta, consulta_catalogo, demanda)


def _actualizar_resumen_sesion(interaccion, uso_pretendido=''):
    defaults = {
        'inicio_en': interaccion.fecha_hora or timezone.now(),
        'ultimo_evento_en': interaccion.fecha_hora or timezone.now(),
        'total_preguntas': interaccion.numero_pregunta,
        'ultima_pregunta': interaccion.numero_pregunta,
        'ultima_intencion': (interaccion.metadata or {}).get('intencion', ''),
        'ultimo_guardrail': interaccion.guardrail or '',
        'escalada': bool(interaccion.escalado_whatsapp),
        'uso_pretendido': uso_pretendido or (interaccion.metadata or {}).get('uso_pretendido', ''),
    }
    resumen, created = SesionChatResumen.objects.get_or_create(
        cliente=interaccion.cliente,
        sesion_id=interaccion.sesion_id,
        defaults=defaults,
    )
    if created:
        return resumen

    updates = []
    fecha = interaccion.fecha_hora or timezone.now()
    if fecha < resumen.inicio_en:
        resumen.inicio_en = fecha
        updates.append('inicio_en')
    if fecha >= resumen.ultimo_evento_en:
        resumen.ultimo_evento_en = fecha
        resumen.ultima_pregunta = interaccion.numero_pregunta
        resumen.ultima_intencion = defaults['ultima_intencion']
        resumen.ultimo_guardrail = defaults['ultimo_guardrail']
        resumen.escalada = bool(interaccion.escalado_whatsapp)
        if defaults['uso_pretendido']:
            resumen.uso_pretendido = defaults['uso_pretendido']
        updates.extend([
            'ultimo_evento_en',
            'ultima_pregunta',
            'ultima_intencion',
            'ultimo_guardrail',
            'escalada',
            'uso_pretendido',
        ])
    if interaccion.numero_pregunta > resumen.total_preguntas:
        resumen.total_preguntas = interaccion.numero_pregunta
        updates.append('total_preguntas')
    if updates:
        resumen.save(update_fields=list(dict.fromkeys(updates)))
    return resumen


def marcar_sesion_con_cotizacion(interaccion):
    if interaccion is None:
        return
    SesionChatResumen.objects.update_or_create(
        cliente=interaccion.cliente,
        sesion_id=interaccion.sesion_id,
        defaults={
            'inicio_en': interaccion.fecha_hora or timezone.now(),
            'ultimo_evento_en': interaccion.fecha_hora or timezone.now(),
            'total_preguntas': interaccion.numero_pregunta,
            'ultima_pregunta': interaccion.numero_pregunta,
            'ultima_intencion': (interaccion.metadata or {}).get('intencion', ''),
            'ultimo_guardrail': interaccion.guardrail or '',
            'escalada': bool(interaccion.escalado_whatsapp),
            'uso_pretendido': (interaccion.metadata or {}).get('uso_pretendido', ''),
            'tuvo_cotizacion': True,
        },
    )


def _registrar_consultas_producto(interaccion, ids, tipo_evento):
    ids_limpios = []
    vistos = set()
    for raw in ids:
        try:
            producto_id = int(raw)
        except (TypeError, ValueError):
            continue
        if producto_id <= 0 or producto_id in vistos:
            continue
        vistos.add(producto_id)
        ids_limpios.append(producto_id)
    for producto_id in ids_limpios:
        ConsultaProducto.objects.get_or_create(
            interaccion=interaccion,
            producto_id=producto_id,
            tipo_evento=tipo_evento,
        )


def _registrar_demanda(interaccion, pregunta, consulta_catalogo, demanda):
    if not demanda:
        return
    consulta = demanda.get('consulta') or consulta_catalogo or {}
    categorias = consulta.get('categorias') or []
    categoria_detectada = ', '.join(categorias[:3])
    termino = (pregunta or '').strip()[:200]

    for producto in demanda.get('agotados', []):
        DemandaInsatisfecha.objects.get_or_create(
            interaccion=interaccion,
            producto=producto,
            tipo=DemandaInsatisfecha.Tipo.AGOTADO,
            defaults={
                'cliente': interaccion.cliente,
                'sesion_id': interaccion.sesion_id,
                'termino_busqueda': termino,
                'categoria_detectada': categoria_detectada[:120],
                'metadata': {
                    'categoria_producto': getattr(producto.categoria, 'nombre', ''),
                },
            },
        )

    if demanda.get('sin_coincidencia'):
        DemandaInsatisfecha.objects.get_or_create(
            interaccion=interaccion,
            producto=None,
            tipo=DemandaInsatisfecha.Tipo.SIN_COINCIDENCIA,
            defaults={
                'cliente': interaccion.cliente,
                'sesion_id': interaccion.sesion_id,
                'termino_busqueda': termino,
                'categoria_detectada': categoria_detectada[:120],
                'metadata': {'categorias_detectadas': categorias},
            },
        )


def registrar_consultas_cotizacion(interaccion, detalles):
    if interaccion is None:
        return
    for detalle in detalles:
        ConsultaProducto.objects.get_or_create(
            interaccion=interaccion,
            producto=detalle.producto,
            tipo_evento=ConsultaProducto.TipoEvento.COTIZACION,
        )
