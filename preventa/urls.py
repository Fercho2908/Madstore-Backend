from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import (
    ClienteViewSet,
    CompatibilidadView,
    CotizacionViewSet,
    InteraccionPreventaViewSet,
    RecomendacionView,
)
from .views_estadisticas import (
    AbandonoSesionesEstadisticasView,
    ConversionWhatsAppEstadisticasView,
    CotizacionesEstadisticasView,
    DemandaInsatisfechaEstadisticasView,
    EscalamientoEstadisticasView,
    RankingProductosEstadisticasView,
    ResumenEstadisticasView,
    UsosPretendidosEstadisticasView,
    VolumenConsultasEstadisticasView,
    WhatsAppClickRedirectView,
)

router = DefaultRouter()
router.register('clientes', ClienteViewSet, basename='cliente')
router.register('interacciones', InteraccionPreventaViewSet, basename='interaccion')
router.register('cotizaciones', CotizacionViewSet, basename='cotizacion')

urlpatterns = [
    path('compatibilidad/', CompatibilidadView.as_view(), name='compatibilidad'),
    path('recomendaciones/', RecomendacionView.as_view(), name='recomendacion'),
    path('whatsapp/click/', WhatsAppClickRedirectView.as_view(), name='whatsapp-click'),
    path('estadisticas/resumen/', ResumenEstadisticasView.as_view(), name='stats-resumen'),
    path('estadisticas/consultas/', VolumenConsultasEstadisticasView.as_view(), name='stats-consultas'),
    path('estadisticas/escalamiento/', EscalamientoEstadisticasView.as_view(), name='stats-escalamiento'),
    path('estadisticas/productos-ranking/', RankingProductosEstadisticasView.as_view(), name='stats-ranking'),
    path('estadisticas/demanda-insatisfecha/', DemandaInsatisfechaEstadisticasView.as_view(), name='stats-demanda'),
    path('estadisticas/cotizaciones/', CotizacionesEstadisticasView.as_view(), name='stats-cotizaciones'),
    path('estadisticas/conversion-whatsapp/', ConversionWhatsAppEstadisticasView.as_view(), name='stats-conversion'),
    path('estadisticas/abandono-sesiones/', AbandonoSesionesEstadisticasView.as_view(), name='stats-abandono'),
    path('estadisticas/usos-pretendidos/', UsosPretendidosEstadisticasView.as_view(), name='stats-usos'),
] + router.urls
