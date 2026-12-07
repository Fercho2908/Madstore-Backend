from datetime import timedelta
from uuid import uuid4

from django.contrib.auth.models import User
from django.core.cache import cache
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from catalogo.models import Categoria, Producto
from usuarios.models import *  # noqa
from usuarios.roles import Rol, asignar_rol, crear_roles_por_defecto
from .models import (
    ClickWhatsApp,
    Cliente,
    ConsultaProducto,
    Cotizacion,
    DemandaInsatisfecha,
    InteraccionPreventa,
    SesionChatResumen,
)
from .services.cotizaciones import crear_cotizacion
from .services.eventos import registrar_eventos_chat


class EstadisticasAPITests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        crear_roles_por_defecto()
        cls.admin_user = User.objects.create_user(
            username='adminstats', password='password123', is_staff=True
        )
        asignar_rol(cls.admin_user, Rol.ADMINISTRADOR)

        cls.ventas_user = User.objects.create_user(
            username='ventasstats', password='password123'
        )
        asignar_rol(cls.ventas_user, Rol.VENTAS)

        cls.cliente_user = User.objects.create_user(
            username='clientestats', password='password123'
        )
        asignar_rol(cls.cliente_user, Rol.CLIENTE)
        cls.cliente = Cliente.objects.create(
            usuario=cls.cliente_user, nombre='Cliente Test'
        )

        cls.cat = Categoria.objects.create(nombre='Laptops')
        cls.prod_disp = Producto.objects.create(
            categoria=cls.cat,
            nombre_producto='Laptop Gamer Pro',
            precio_usd=1200.00,
            disponible=True,
            stock_fisico=5,
        )
        cls.prod_agotado = Producto.objects.create(
            categoria=cls.cat,
            nombre_producto='Laptop Agotada',
            precio_usd=900.00,
            disponible=False,
            stock_fisico=0,
        )

    def setUp(self):
        cache.clear()
        self.interaccion = InteraccionPreventa.objects.create(
            cliente=self.cliente,
            pregunta_usuario='Busco una laptop',
            respuesta_ia='Aquí tienes opciones',
            escalado_whatsapp=True,
            guardrail='escalado:compra',
            metadata={'escalado': {'tipo': 'compra', 'motivo': 'comprar'}},
        )

    def test_acceso_restringido_a_internos(self):
        self.client.force_authenticate(user=self.cliente_user)
        url = reverse('stats-resumen')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_resumen_estadisticas_admin(self):
        self.client.force_authenticate(user=self.admin_user)
        url = reverse('stats-resumen')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()
        self.assertIn('consultas', data)
        self.assertIn('sesiones', data)
        self.assertIn('whatsapp', data)
        self.assertEqual(data['consultas']['total'], 1)
        self.assertEqual(data['consultas']['escaladas'], 1)

    def test_volumen_consultas(self):
        self.client.force_authenticate(user=self.admin_user)
        url = reverse('stats-consultas')
        response = self.client.get(url, {'intervalo': 'day'})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('series', response.json())

    def test_escalamiento_stats(self):
        self.client.force_authenticate(user=self.admin_user)
        url = reverse('stats-escalamiento')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.json()
        self.assertEqual(data['escaladas'], 1)
        self.assertTrue(len(data['por_tipo_escalado']) > 0)

    def test_ranking_productos(self):
        self.client.force_authenticate(user=self.admin_user)
        url = reverse('stats-ranking')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('resultados', response.json())

    def test_demanda_insatisfecha_y_click_whatsapp(self):
        self.client.force_authenticate(user=self.admin_user)
        url = reverse('stats-demanda')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        click_url = reverse('whatsapp-click')
        from .services.whatsapp_tracking import (
            build_tracking_payload,
            sign_tracking_payload,
        )

        token = sign_tracking_payload(
            build_tracking_payload(origen='chat', interaccion=self.interaccion)
        )
        resp_click = self.client.get(click_url, {'t': token}, follow=False)
        self.assertEqual(resp_click.status_code, status.HTTP_302_FOUND)

    def test_ventas_puede_consultar_todas_las_estadisticas(self):
        self.client.force_authenticate(user=self.ventas_user)
        urls = (
            reverse('stats-resumen'),
            reverse('stats-consultas'),
            reverse('stats-escalamiento'),
            reverse('stats-ranking'),
            reverse('stats-demanda'),
            reverse('stats-cotizaciones'),
            reverse('stats-conversion'),
            reverse('stats-abandono'),
            reverse('stats-usos'),
        )
        for url in urls:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_fecha_hasta_incluye_todo_el_dia(self):
        self.client.force_authenticate(user=self.admin_user)
        hoy = timezone.localdate()
        response = self.client.get(
            reverse('stats-resumen'),
            {'fecha_desde': hoy.isoformat(), 'fecha_hasta': hoy.isoformat()},
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json()['consultas']['total'], 1)

    def test_recolecta_consultas_y_demanda_insatisfecha(self):
        self.interaccion.metadata = {
            'productos_catalogo': [self.prod_disp.id_producto],
            'seleccion': [self.prod_disp.id_producto],
            'intencion': 'consulta_catalogo',
        }
        self.interaccion.save(update_fields=['metadata'])

        registrar_eventos_chat(
            interaccion=self.interaccion,
            pregunta='Busco una laptop agotada',
            consulta_catalogo={'categorias': ['Laptops']},
            demanda={
                'consulta': {'categorias': ['Laptops']},
                'agotados': [self.prod_agotado],
                'sin_coincidencia': True,
            },
            uso_pretendido=Cotizacion.UsoPretendido.GAMING,
        )

        self.assertEqual(ConsultaProducto.objects.count(), 2)
        self.assertEqual(
            DemandaInsatisfecha.objects.filter(
                tipo=DemandaInsatisfecha.Tipo.AGOTADO
            ).count(),
            1,
        )
        self.assertEqual(
            DemandaInsatisfecha.objects.filter(
                tipo=DemandaInsatisfecha.Tipo.SIN_COINCIDENCIA
            ).count(),
            1,
        )
        resumen = SesionChatResumen.objects.get(
            cliente=self.cliente,
            sesion_id=self.interaccion.sesion_id,
        )
        self.assertEqual(resumen.total_preguntas, 1)
        self.assertEqual(resumen.uso_pretendido, Cotizacion.UsoPretendido.GAMING)

        self.client.force_authenticate(user=self.admin_user)
        ranking = self.client.get(reverse('stats-ranking')).json()
        self.assertEqual(ranking['resultados'][0]['total'], 2)
        demanda = self.client.get(reverse('stats-demanda')).json()
        self.assertEqual(demanda['total'], 2)
        usos = self.client.get(reverse('stats-usos')).json()
        self.assertEqual(
            usos['sesiones_chat'][0]['uso_pretendido'],
            Cotizacion.UsoPretendido.GAMING,
        )

    def test_conversion_whatsapp_no_supera_cien_por_ciento(self):
        ClickWhatsApp.objects.create(
            origen=ClickWhatsApp.Origen.CHAT,
            interaccion=self.interaccion,
            sesion_id=self.interaccion.sesion_id,
        )
        ClickWhatsApp.objects.create(
            origen=ClickWhatsApp.Origen.COTIZACION,
            sesion_id=uuid4(),
        )
        self.client.force_authenticate(user=self.admin_user)
        data = self.client.get(reverse('stats-conversion')).json()
        self.assertEqual(data['clicks'], 2)
        self.assertEqual(data['clicks_chat'], 1)
        self.assertEqual(data['sesiones_contactadas'], 1)
        self.assertLessEqual(data['tasa_conversion'], 1)

    def test_abandono_y_cotizaciones_alimentan_estadisticas(self):
        ahora = timezone.now()
        SesionChatResumen.objects.create(
            cliente=self.cliente,
            sesion_id=uuid4(),
            inicio_en=ahora - timedelta(hours=3),
            ultimo_evento_en=ahora - timedelta(hours=2),
            total_preguntas=2,
            ultima_pregunta=2,
            ultima_intencion='recomendacion',
            uso_pretendido=Cotizacion.UsoPretendido.GAMING,
        )
        crear_cotizacion(
            cliente=self.cliente,
            uso_pretendido=Cotizacion.UsoPretendido.GAMING,
            items=[{'producto_id': self.prod_disp.id_producto, 'cantidad': 1}],
        )

        self.client.force_authenticate(user=self.admin_user)
        abandono = self.client.get(reverse('stats-abandono')).json()
        self.assertEqual(abandono['abandonadas'], 1)
        self.assertEqual(abandono['tasa_abandono'], 1)

        cotizaciones = self.client.get(reverse('stats-cotizaciones')).json()
        self.assertEqual(cotizaciones['total'], 1)
        self.assertEqual(cotizaciones['monto_total_usd'], 1200)

        usos = self.client.get(reverse('stats-usos')).json()
        self.assertEqual(usos['cotizaciones'][0]['uso_pretendido'], 'Gaming')
        self.assertEqual(usos['sesiones_chat'][0]['total'], 2)
