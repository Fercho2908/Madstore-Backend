from datetime import date, datetime, time, timedelta

from django.conf import settings
from django.db.models import Avg, Count, Max, Q, Sum
from django.db.models.functions import TruncDate, TruncHour
from django.utils import timezone

from ..models import (
    ClickWhatsApp,
    ConsultaProducto,
    Cotizacion,
    DemandaInsatisfecha,
    InteraccionPreventa,
    SesionChatResumen,
)


def _parse_fecha(valor, default=None, end=False):
    if not valor:
        return default
    if isinstance(valor, datetime):
        dt = valor
    else:
        try:
            if len(valor) == 10:
                d = date.fromisoformat(valor)
                dt = datetime.combine(d, time.max if end else time.min)
            else:
                dt = datetime.fromisoformat(valor)
        except ValueError:
            return default
    if timezone.is_naive(dt):
        dt = timezone.make_aware(dt, timezone.get_current_timezone())
    return dt


def rango_fechas(params):
    ahora = timezone.now()
    hasta = _parse_fecha(params.get('fecha_hasta'), default=ahora, end=True)
    desde = _parse_fecha(
        params.get('fecha_desde'),
        default=hasta - timedelta(days=30),
        end=False,
    )
    if desde > hasta:
        desde, hasta = hasta, desde
    return desde, hasta


def resumen_dashboard(desde, hasta):
    consultas = InteraccionPreventa.objects.filter(fecha_hora__range=(desde, hasta))
    cotizaciones = Cotizacion.objects.filter(fecha_creacion__range=(desde, hasta))
    clicks = ClickWhatsApp.objects.filter(creado_en__range=(desde, hasta))

    total_consultas = consultas.count()
    escaladas = consultas.filter(escalado_whatsapp=True).count()
    autonomas = total_consultas - escaladas
    sesiones = consultas.values('cliente_id', 'sesion_id').distinct().count()
    sesiones_escaladas = (
        consultas.filter(escalado_whatsapp=True)
        .values('cliente_id', 'sesion_id')
        .distinct()
        .count()
    )
    preguntas_por_sesion = (
        consultas.values('cliente_id', 'sesion_id')
        .annotate(total=Max('numero_pregunta'))
        .aggregate(promedio=Avg('total'))['promedio']
        or 0
    )

    total_cotizaciones = cotizaciones.count()
    monto_cotizaciones = cotizaciones.aggregate(
        total=Sum('monto_total_usd')
    )['total'] or 0
    total_clicks = clicks.count()
    clicks_chat = clicks.filter(origen=ClickWhatsApp.Origen.CHAT)
    sesiones_con_click = set(
        clicks_chat.exclude(sesion_id__isnull=True).values_list(
            'sesion_id', flat=True
        )
    )
    sesiones_escaladas_ids = set(
        consultas.filter(escalado_whatsapp=True).values_list(
            'sesion_id', flat=True
        )
    )
    sesiones_contactadas = len(sesiones_con_click & sesiones_escaladas_ids)
    tasa_conversion = (
        sesiones_contactadas / sesiones_escaladas
        if sesiones_escaladas
        else 0
    )

    timeout_min = int(
        getattr(settings, 'CHAT_SESSION_TIMEOUT_MINUTES', 60)
    )
    limite_abandono = timezone.now() - timedelta(minutes=timeout_min)
    sesiones_cerradas = SesionChatResumen.objects.filter(
        ultimo_evento_en__range=(desde, hasta),
        ultimo_evento_en__lt=limite_abandono,
    )
    abandonadas = sesiones_cerradas.filter(tuvo_cotizacion=False).count()
    total_cerradas = sesiones_cerradas.count()

    return {
        'rango': {'desde': desde, 'hasta': hasta},
        'consultas': {
            'total': total_consultas,
            'autonomas': autonomas,
            'escaladas': escaladas,
            'tasa_autonomas': (autonomas / total_consultas) if total_consultas else 0,
            'tasa_escaladas': (escaladas / total_consultas) if total_consultas else 0,
        },
        'sesiones': {
            'total': sesiones,
            'escaladas': sesiones_escaladas,
            'promedio_preguntas': round(float(preguntas_por_sesion), 2),
            'abandonadas': abandonadas,
            'cerradas': total_cerradas,
            'tasa_abandono': (abandonadas / total_cerradas) if total_cerradas else 0,
        },
        'cotizaciones': {
            'total': total_cotizaciones,
            'monto_total_usd': float(monto_cotizaciones),
        },
        'whatsapp': {
            'ctas': sesiones_escaladas,
            'clicks': total_clicks,
            'clicks_chat': clicks_chat.count(),
            'sesiones_contactadas': sesiones_contactadas,
            'tasa_conversion': round(float(tasa_conversion), 4),
        },
    }


def volumen_consultas(desde, hasta, intervalo='day'):
    trunc = TruncHour('fecha_hora') if intervalo == 'hour' else TruncDate('fecha_hora')
    qs = (
        InteraccionPreventa.objects.filter(fecha_hora__range=(desde, hasta))
        .annotate(periodo=trunc)
        .values('periodo')
        .annotate(
            total=Count('id_interaccion'),
            autonomas=Count('id_interaccion', filter=Q(escalado_whatsapp=False)),
            escaladas=Count('id_interaccion', filter=Q(escalado_whatsapp=True)),
        )
        .order_by('periodo')
    )
    return list(qs)


def escalamiento(desde, hasta):
    qs = InteraccionPreventa.objects.filter(fecha_hora__range=(desde, hasta))
    por_guardrail = list(
        qs.exclude(guardrail='')
        .values('guardrail')
        .annotate(total=Count('id_interaccion'))
        .order_by('-total')
    )
    por_tipo = {}
    for interaccion in qs.filter(escalado_whatsapp=True).only('metadata'):
        tipo = ((interaccion.metadata or {}).get('escalado') or {}).get('tipo') or 'otro'
        por_tipo[tipo] = por_tipo.get(tipo, 0) + 1
    return {
        'total': qs.count(),
        'autonomas': qs.filter(escalado_whatsapp=False).count(),
        'escaladas': qs.filter(escalado_whatsapp=True).count(),
        'por_guardrail': por_guardrail,
        'por_tipo_escalado': [
            {'tipo': k, 'total': v}
            for k, v in sorted(por_tipo.items(), key=lambda item: -item[1])
        ],
    }


def ranking_productos(desde, hasta, limite=10):
    qs = (
        ConsultaProducto.objects.filter(creado_en__range=(desde, hasta))
        .values(
            'producto_id',
            'producto__nombre_producto',
            'producto__categoria__nombre',
            'producto__disponible',
        )
        .annotate(
            total=Count('id_consulta_producto'),
            catalogo=Count(
                'id_consulta_producto',
                filter=Q(tipo_evento=ConsultaProducto.TipoEvento.CATALOGO_CONTEXTO),
            ),
            recomendaciones=Count(
                'id_consulta_producto',
                filter=Q(tipo_evento=ConsultaProducto.TipoEvento.RECOMENDACION),
            ),
            cotizaciones=Count(
                'id_consulta_producto',
                filter=Q(tipo_evento=ConsultaProducto.TipoEvento.COTIZACION),
            ),
        )
        .order_by('-total', 'producto__nombre_producto')[:limite]
    )
    return list(qs)


def demanda_insatisfecha(desde, hasta, limite=10):
    qs = DemandaInsatisfecha.objects.filter(creado_en__range=(desde, hasta))
    agotados = list(
        qs.filter(tipo=DemandaInsatisfecha.Tipo.AGOTADO)
        .values(
            'producto_id',
            'producto__nombre_producto',
            'producto__disponible',
            'categoria_detectada',
        )
        .annotate(total=Count('id_demanda'))
        .order_by('-total')[:limite]
    )
    sin_coincidencia = list(
        qs.filter(tipo=DemandaInsatisfecha.Tipo.SIN_COINCIDENCIA)
        .values('termino_busqueda', 'categoria_detectada')
        .annotate(total=Count('id_demanda'))
        .order_by('-total')[:limite]
    )
    return {
        'total': qs.count(),
        'agotados': agotados,
        'sin_coincidencia': sin_coincidencia,
    }


def cotizaciones_stats(desde, hasta):
    qs = Cotizacion.objects.filter(fecha_creacion__range=(desde, hasta))
    por_estado = list(qs.values('estado').annotate(total=Count('id_cotizacion')).order_by('-total'))
    por_origen = list(qs.values('origen_recomendacion').annotate(total=Count('id_cotizacion')).order_by('-total'))
    por_uso = list(qs.values('uso_pretendido').annotate(total=Count('id_cotizacion')).order_by('-total'))
    serie = list(
        qs.annotate(periodo=TruncDate('fecha_creacion'))
        .values('periodo')
        .annotate(total=Count('id_cotizacion'))
        .order_by('periodo')
    )
    monto_total = qs.aggregate(total=Sum('monto_total_usd'))['total'] or 0
    return {
        'total': qs.count(),
        'monto_total_usd': float(monto_total),
        'por_estado': por_estado,
        'por_origen': por_origen,
        'por_uso_pretendido': por_uso,
        'serie': serie,
    }


def conversion_whatsapp(desde, hasta):
    consultas = InteraccionPreventa.objects.filter(fecha_hora__range=(desde, hasta))
    clicks = ClickWhatsApp.objects.filter(creado_en__range=(desde, hasta))
    sesiones_escaladas = (
        consultas.filter(escalado_whatsapp=True)
        .values('cliente_id', 'sesion_id')
        .distinct()
        .count()
    )
    clicks_chat = clicks.filter(origen=ClickWhatsApp.Origen.CHAT)
    sesiones_con_click = set(
        clicks_chat.exclude(sesion_id__isnull=True).values_list(
            'sesion_id', flat=True
        )
    )
    sesiones_escaladas_ids = set(
        consultas.filter(escalado_whatsapp=True).values_list(
            'sesion_id', flat=True
        )
    )
    sesiones_contactadas = len(sesiones_con_click & sesiones_escaladas_ids)
    total_clicks = clicks.count()
    por_origen = list(
        clicks.values('origen').annotate(total=Count('id_click')).order_by('-total')
    )
    return {
        'ctas': sesiones_escaladas,
        'clicks': total_clicks,
        'clicks_chat': clicks_chat.count(),
        'sesiones_contactadas': sesiones_contactadas,
        'tasa_conversion': (
            round((sesiones_contactadas / sesiones_escaladas), 4)
            if sesiones_escaladas
            else 0
        ),
        'por_origen': por_origen,
    }


def abandono_sesiones(desde, hasta):
    from django.conf import settings

    timeout_min = int(getattr(settings, 'CHAT_SESSION_TIMEOUT_MINUTES', 60))
    limite = timezone.now() - timedelta(minutes=timeout_min)
    qs = SesionChatResumen.objects.filter(
        ultimo_evento_en__range=(desde, hasta),
        ultimo_evento_en__lt=limite,
    )
    cerradas = qs.count()
    abandonadas_qs = qs.filter(tuvo_cotizacion=False)
    abandonadas = abandonadas_qs.count()
    por_paso = list(
        abandonadas_qs.values('ultima_pregunta')
        .annotate(total=Count('id_resumen'))
        .order_by('ultima_pregunta')
    )
    por_intencion = list(
        abandonadas_qs.values('ultima_intencion', 'ultimo_guardrail')
        .annotate(total=Count('id_resumen'))
        .order_by('-total')
    )
    return {
        'cerradas': cerradas,
        'abandonadas': abandonadas,
        'tasa_abandono': round((abandonadas / cerradas), 4) if cerradas else 0,
        'por_paso': por_paso,
        'por_intencion_guardrail': por_intencion,
    }


def usos_pretendidos(desde, hasta):
    cotizaciones = list(
        Cotizacion.objects.filter(fecha_creacion__range=(desde, hasta))
        .values('uso_pretendido')
        .annotate(total=Count('id_cotizacion'))
        .order_by('-total')
    )
    sesiones = list(
        SesionChatResumen.objects.filter(
            ultimo_evento_en__range=(desde, hasta)
        )
        .exclude(uso_pretendido='')
        .values('uso_pretendido')
        .annotate(total=Count('id_resumen'))
        .order_by('-total')
    )
    return {
        'cotizaciones': cotizaciones,
        'sesiones_chat': sesiones,
        'categorias_disponibles': [c for c, _ in Cotizacion.UsoPretendido.choices],
    }
