from django.contrib import admin

from .models import (
    ClickWhatsApp,
    Cliente,
    ConsultaProducto,
    Cotizacion,
    DemandaInsatisfecha,
    DetalleCotizacion,
    InteraccionPreventa,
    SesionChatResumen,
)


@admin.register(Cliente)
class ClienteAdmin(admin.ModelAdmin):
    list_display = (
        'id_cliente',
        'nombre',
        'telefono',
        'usuario',
        'fecha_registro',
    )
    search_fields = ('nombre', 'telefono', 'usuario__username', 'usuario__email')
    list_select_related = ('usuario',)


@admin.register(InteraccionPreventa)
class InteraccionPreventaAdmin(admin.ModelAdmin):
    list_display = (
        'id_interaccion',
        'cliente',
        'sesion_id',
        'numero_pregunta',
        'escalado_whatsapp',
        'fecha_hora',
    )
    search_fields = ('cliente__nombre', 'pregunta_usuario', 'respuesta_ia')
    list_select_related = ('cliente',)


class DetalleCotizacionInline(admin.TabularInline):
    model = DetalleCotizacion
    extra = 1
    autocomplete_fields = ('producto',)


@admin.register(Cotizacion)
class CotizacionAdmin(admin.ModelAdmin):
    list_display = (
        'id_cotizacion',
        'cliente',
        'monto_total_usd',
        'uso_pretendido',
        'estado',
        'origen_recomendacion',
        'stock_descontado',
        'fecha_creacion',
    )
    list_filter = (
        'estado',
        'uso_pretendido',
        'origen_recomendacion',
        'stock_descontado',
    )
    search_fields = ('cliente__nombre', 'interaccion__pregunta_usuario')
    list_select_related = ('cliente', 'interaccion')
    inlines = (DetalleCotizacionInline,)


@admin.register(DetalleCotizacion)
class DetalleCotizacionAdmin(admin.ModelAdmin):
    list_display = (
        'id_detalle',
        'cotizacion',
        'producto',
        'cantidad',
        'precio_unitario_usd',
    )
    search_fields = ('cotizacion__cliente__nombre', 'producto__nombre_producto')
    list_select_related = ('cotizacion', 'producto')


class EventoEstadisticaAdmin(admin.ModelAdmin):
    has_add_permission = lambda self, request: False
    has_change_permission = lambda self, request: False


@admin.register(ClickWhatsApp)
class ClickWhatsAppAdmin(EventoEstadisticaAdmin):
    list_display = ('id_click', 'origen', 'cliente', 'interaccion', 'creado_en')
    list_filter = ('origen', 'creado_en')
    search_fields = ('cliente__nombre', 'metadata')
    list_select_related = ('cliente', 'interaccion', 'cotizacion')
    date_hierarchy = 'creado_en'


@admin.register(ConsultaProducto)
class ConsultaProductoAdmin(EventoEstadisticaAdmin):
    list_display = (
        'id_consulta_producto',
        'producto',
        'tipo_evento',
        'interaccion',
        'creado_en',
    )
    list_filter = ('tipo_evento', 'creado_en')
    search_fields = ('producto__nombre_producto', 'interaccion__pregunta_usuario')
    list_select_related = ('producto', 'interaccion')
    date_hierarchy = 'creado_en'


@admin.register(DemandaInsatisfecha)
class DemandaInsatisfechaAdmin(EventoEstadisticaAdmin):
    list_display = (
        'id_demanda',
        'tipo',
        'producto',
        'termino_busqueda',
        'categoria_detectada',
        'creado_en',
    )
    list_filter = ('tipo', 'creado_en')
    search_fields = ('termino_busqueda', 'producto__nombre_producto')
    list_select_related = ('producto', 'interaccion', 'cliente')
    date_hierarchy = 'creado_en'


@admin.register(SesionChatResumen)
class SesionChatResumenAdmin(EventoEstadisticaAdmin):
    list_display = (
        'id_resumen',
        'cliente',
        'sesion_id',
        'total_preguntas',
        'escalada',
        'tuvo_cotizacion',
        'uso_pretendido',
        'ultimo_evento_en',
    )
    list_filter = ('escalada', 'tuvo_cotizacion', 'uso_pretendido')
    search_fields = ('cliente__nombre', 'sesion_id')
    list_select_related = ('cliente',)
    date_hierarchy = 'ultimo_evento_en'
