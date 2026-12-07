from django.core import signing
from django.http import HttpResponseRedirect
from django.utils.decorators import method_decorator
from django.views.decorators.clickjacking import xframe_options_deny
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from usuarios.permissions import EsPersonalInterno

from .services import estadisticas
from .services.whatsapp import whatsapp_mensaje_url
from .services.whatsapp_tracking import SALT, registrar_click


class EstadisticasBaseView(APIView):
    permission_classes = [EsPersonalInterno]
    throttle_scope = 'recommendation'

    def get_rango(self, request):
        return estadisticas.rango_fechas(request.query_params)


class ResumenEstadisticasView(EstadisticasBaseView):
    def get(self, request):
        desde, hasta = self.get_rango(request)
        return Response(estadisticas.resumen_dashboard(desde, hasta))


class VolumenConsultasEstadisticasView(EstadisticasBaseView):
    def get(self, request):
        desde, hasta = self.get_rango(request)
        intervalo = request.query_params.get('intervalo', 'day')
        if intervalo not in ('day', 'hour'):
            intervalo = 'day'
        return Response({
            'rango': {'desde': desde, 'hasta': hasta},
            'intervalo': intervalo,
            'series': estadisticas.volumen_consultas(desde, hasta, intervalo),
        })


class EscalamientoEstadisticasView(EstadisticasBaseView):
    def get(self, request):
        desde, hasta = self.get_rango(request)
        data = estadisticas.escalamiento(desde, hasta)
        data['rango'] = {'desde': desde, 'hasta': hasta}
        return Response(data)


class RankingProductosEstadisticasView(EstadisticasBaseView):
    def get(self, request):
        desde, hasta = self.get_rango(request)
        limite = request.query_params.get('limit', '10')
        try:
            limite = max(1, min(int(limite), 50))
        except ValueError:
            limite = 10
        return Response({
            'rango': {'desde': desde, 'hasta': hasta},
            'resultados': estadisticas.ranking_productos(desde, hasta, limite),
        })


class DemandaInsatisfechaEstadisticasView(EstadisticasBaseView):
    def get(self, request):
        desde, hasta = self.get_rango(request)
        limite = request.query_params.get('limit', '10')
        try:
            limite = max(1, min(int(limite), 50))
        except ValueError:
            limite = 10
        data = estadisticas.demanda_insatisfecha(desde, hasta, limite)
        data['rango'] = {'desde': desde, 'hasta': hasta}
        return Response(data)


class CotizacionesEstadisticasView(EstadisticasBaseView):
    def get(self, request):
        desde, hasta = self.get_rango(request)
        data = estadisticas.cotizaciones_stats(desde, hasta)
        data['rango'] = {'desde': desde, 'hasta': hasta}
        return Response(data)


class ConversionWhatsAppEstadisticasView(EstadisticasBaseView):
    def get(self, request):
        desde, hasta = self.get_rango(request)
        data = estadisticas.conversion_whatsapp(desde, hasta)
        data['rango'] = {'desde': desde, 'hasta': hasta}
        return Response(data)


class AbandonoSesionesEstadisticasView(EstadisticasBaseView):
    def get(self, request):
        desde, hasta = self.get_rango(request)
        data = estadisticas.abandono_sesiones(desde, hasta)
        data['rango'] = {'desde': desde, 'hasta': hasta}
        return Response(data)


class UsosPretendidosEstadisticasView(EstadisticasBaseView):
    def get(self, request):
        desde, hasta = self.get_rango(request)
        data = estadisticas.usos_pretendidos(desde, hasta)
        data['rango'] = {'desde': desde, 'hasta': hasta}
        return Response(data)


@method_decorator(xframe_options_deny, name='dispatch')
class WhatsAppClickRedirectView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = 'chat'

    def get(self, request):
        token = request.query_params.get('t', '')
        if not token:
            return Response({'detail': 'Token requerido.'}, status=400)
        try:
            payload = signing.loads(token, salt=SALT, max_age=60 * 60 * 24 * 30)
        except signing.BadSignature:
            return Response({'detail': 'Token inválido.'}, status=400)
        except signing.SignatureExpired:
            return Response({'detail': 'Token expirado.'}, status=400)

        registrar_click(payload)

        mensaje = payload.get('m') or 'Hola, necesito ayuda con una cotización.'
        destino = whatsapp_mensaje_url(mensaje)
        return HttpResponseRedirect(destino)
