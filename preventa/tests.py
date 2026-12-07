from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework import status
from rest_framework.test import APITestCase

from catalogo.models import Categoria, Producto
from catalogo.services.disponibilidad import (
    CONSULTAR,
    DISPONIBLE,
    con_disponibilidad,
    reserva_horas,
    unidades_reservadas_por_producto,
)
from usuarios.roles import Rol, asignar_rol, crear_roles_por_defecto

from .models import Cliente, Cotizacion
from .services.recomendaciones import recomendar

User = get_user_model()


class PreventaTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        crear_roles_por_defecto()
        call_command('seed_catalogo', verbosity=0)

        cls.cliente_user = User.objects.create_user(
            username='cliente_preventa',
            email='cliente@example.com',
            password='ClaveSegura123',
        )
        asignar_rol(cls.cliente_user, Rol.CLIENTE)
        cls.cliente = Cliente.objects.create(
            usuario=cls.cliente_user,
            nombre='Cliente Preventa',
            telefono='04140000000',
        )

        cls.ventas_user = User.objects.create_user(
            username='ventas_preventa',
            password='ClaveSegura123',
        )
        asignar_rol(cls.ventas_user, Rol.VENTAS)

        cls.admin_user = User.objects.create_user(
            username='admin_preventa',
            password='ClaveSegura123',
        )
        asignar_rol(cls.admin_user, Rol.ADMINISTRADOR)

        cls.productos = {
            producto.nombre_producto: producto
            for producto in Producto.objects.all()
        }

    def _items(self):
        nombres = (
            'AMD Ryzen 5 5600',
            'Placa AM4 B550',
            'DDR4 16 GB (2 x 8 GB) 3200 MHz',
            'SSD NVMe 1 TB Gen4',
            'NVIDIA GeForce RTX 4060 8 GB',
            'Fuente 650 W 80 Plus Bronze',
            'Gabinete ATX con panel lateral y buen flujo de aire',
        )
        return [
            {'producto_id': self.productos[nombre].id_producto, 'cantidad': 1}
            for nombre in nombres
        ]

    def _crear_cotizacion(self):
        self.client.force_authenticate(self.cliente_user)
        response = self.client.post(
            '/api/preventa/cotizaciones/',
            {
                'uso_pretendido': 'Gaming',
                'items': self._items(),
                'presupuesto_max_usd': '2000.00',
                'notas': 'Equipo para jugar en 1080p',
            },
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        return response

    def test_interacciones_rechaza_sesion_invalida(self):
        self.client.force_authenticate(self.ventas_user)
        response = self.client.get(
            '/api/preventa/interacciones/?sesion_id=no-es-uuid'
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('sesion_id', response.data)

    def test_compatibilidad_de_configuracion_valida(self):
        self.client.force_authenticate(self.cliente_user)
        response = self.client.post(
            '/api/preventa/compatibilidad/',
            {'productos': [item['producto_id'] for item in self._items()]},
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data['compatible'])
        self.assertEqual(response.data['errores'], [])

    def test_compatibilidad_detecta_socket_incompatible(self):
        cpu_am4 = self.productos['AMD Ryzen 5 5600']
        placa_am5 = self.productos['Placa AM5 B650']

        self.client.force_authenticate(self.cliente_user)
        response = self.client.post(
            '/api/preventa/compatibilidad/',
            {'productos': [cpu_am4.id_producto, placa_am5.id_producto]},
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(response.data['compatible'])
        self.assertTrue(response.data['errores'])

    def test_flujo_comprar_y_devolver_cotizacion(self):
        response = self._crear_cotizacion()
        cotizacion_id = response.data['id_cotizacion']
        self.assertEqual(response.data['estado'], Cotizacion.Estado.ENVIADO)
        self.assertEqual(response.data['cliente_nombre'], self.cliente.nombre)

        cpu = self.productos['AMD Ryzen 5 5600']
        stock_inicial = cpu.stock_fisico

        self.client.force_authenticate(self.ventas_user)
        convertida = self.client.post(
            f'/api/preventa/cotizaciones/{cotizacion_id}/convertir/',
            format='json',
        )
        self.assertEqual(convertida.status_code, status.HTTP_200_OK)
        self.assertEqual(
            convertida.data['estado'], Cotizacion.Estado.COMPRA_FINALIZADA
        )
        cpu.refresh_from_db()
        self.assertEqual(cpu.stock_fisico, stock_inicial - 1)

        self.client.force_authenticate(self.admin_user)
        devuelta = self.client.post(
            f'/api/preventa/cotizaciones/{cotizacion_id}/revertir/',
            {'motivo_reversion': 'Cliente devolvió la compra'},
            format='json',
        )
        self.assertEqual(devuelta.status_code, status.HTTP_200_OK)
        self.assertEqual(
            devuelta.data['estado'], Cotizacion.Estado.DEVOLUCION
        )
        cpu.refresh_from_db()
        self.assertEqual(cpu.stock_fisico, stock_inicial)

    def test_no_elimina_cliente_con_cotizaciones(self):
        self._crear_cotizacion()

        self.client.force_authenticate(self.admin_user)
        response = self.client.delete(
            f'/api/preventa/clientes/{self.cliente.id_cliente}/'
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cliente_no_puede_convertir(self):
        response = self._crear_cotizacion()
        cotizacion_id = response.data['id_cotizacion']

        self.client.force_authenticate(self.cliente_user)
        convertida = self.client.post(
            f'/api/preventa/cotizaciones/{cotizacion_id}/convertir/',
            format='json',
        )

        self.assertEqual(convertida.status_code, status.HTTP_403_FORBIDDEN)

    def _parse_datetime(self, valor):
        if isinstance(valor, str):
            return parse_datetime(valor)
        return valor

    def test_reserva_expira_en_activa_al_crear(self):
        response = self._crear_cotizacion()
        expira = self._parse_datetime(response.data['reserva_expira_en'])
        creado = self._parse_datetime(response.data['fecha_creacion'])

        self.assertIsNotNone(expira)
        self.assertGreater(expira, timezone.now())
        diferencia = (expira - creado).total_seconds()
        self.assertAlmostEqual(diferencia, reserva_horas() * 3600, delta=5)

    def test_reserva_expira_en_nula_al_comprar(self):
        response = self._crear_cotizacion()
        cotizacion_id = response.data['id_cotizacion']

        self.client.force_authenticate(self.ventas_user)
        convertida = self.client.post(
            f'/api/preventa/cotizaciones/{cotizacion_id}/convertir/',
            format='json',
        )

        self.assertEqual(convertida.status_code, status.HTTP_200_OK)
        self.assertIsNone(convertida.data['reserva_expira_en'])

    def test_reserva_expira_en_nula_al_cancelar(self):
        response = self._crear_cotizacion()
        cotizacion_id = response.data['id_cotizacion']

        self.client.force_authenticate(self.cliente_user)
        cancelada = self.client.post(
            f'/api/preventa/cotizaciones/{cotizacion_id}/cancelar/',
            format='json',
        )

        self.assertEqual(cancelada.status_code, status.HTTP_200_OK)
        self.assertIsNone(cancelada.data['reserva_expira_en'])

    def test_reserva_expira_en_nula_por_vencimiento(self):
        response = self._crear_cotizacion()
        cotizacion_id = response.data['id_cotizacion']
        Cotizacion.objects.filter(pk=cotizacion_id).update(
            fecha_creacion=timezone.now() - timedelta(hours=48)
        )

        self.client.force_authenticate(self.cliente_user)
        detalle = self.client.get(
            f'/api/preventa/cotizaciones/{cotizacion_id}/'
        )

        self.assertEqual(detalle.status_code, status.HTTP_200_OK)
        self.assertEqual(
            detalle.data['estado'], Cotizacion.Estado.ENVIADO
        )
        self.assertIsNone(detalle.data['reserva_expira_en'])

    def test_cotizacion_respeta_presupuesto(self):
        self.client.force_authenticate(self.cliente_user)
        response = self.client.post(
            '/api/preventa/cotizaciones/',
            {
                'uso_pretendido': 'Gaming',
                'items': self._items(),
                'presupuesto_max_usd': '0.01',
            },
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    @patch('preventa.views.recomendar')
    def test_recomendacion_ia_puede_guardar_cotizacion(self, mock_recomendar):
        productos = [self.productos[nombre] for nombre in (
            'AMD Ryzen 5 5600',
            'Placa AM4 B550',
            'DDR4 16 GB (2 x 8 GB) 3200 MHz',
            'SSD NVMe 1 TB Gen4',
            'NVIDIA GeForce RTX 4060 8 GB',
            'Fuente 650 W 80 Plus Bronze',
            'Gabinete ATX con panel lateral y buen flujo de aire',
        )]
        total = sum(float(producto.precio_usd) for producto in productos)
        mock_recomendar.return_value = {
            'seleccion': [
                {'producto': producto, 'cantidad': 1, 'motivo': 'Compatible'}
                for producto in productos
            ],
            'total': total,
            'compatibilidad': {
                'compatible': True,
                'errores': [],
                'advertencias': [],
            },
            'explicacion': 'Configuración equilibrada para gaming.',
            'confianza': 'alta',
            'advertencias': [],
            'origen': 'IA',
            'modelo': 'gemini-test',
            'prompt_version': 'recomendacion-v1',
            'intentos': 1,
            'fallback': False,
        }

        self.client.force_authenticate(self.cliente_user)
        response = self.client.post(
            '/api/preventa/recomendaciones/',
            {
                'uso_pretendido': 'Gaming',
                'presupuesto_max_usd': '2000.00',
                'guardar_cotizacion': True,
            },
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['origen'], 'IA')
        self.assertIn('cotizacion', response.data)
        self.assertEqual(
            response.data['cotizacion']['origen_recomendacion'],
            Cotizacion.OrigenRecomendacion.IA,
        )
        self.assertEqual(
            Decimal(response.data['cotizacion']['monto_total_usd']),
            Decimal(str(total)).quantize(Decimal('0.01')),
        )

    @patch(
        'preventa.services.recomendaciones._get_client',
        side_effect=RuntimeError('Gemini no disponible'),
    )
    def test_recomendacion_falla_sin_fallback(self, _mock_client):
        with self.assertRaisesMessage(
            Exception,
            'No se pudo generar una recomendación con IA tras 3 intentos',
        ):
            recomendar(
                uso_pretendido='Gaming',
                presupuesto_max_usd='2000.00',
            )

    def test_recomendacion_requiere_presupuesto(self):
        self.client.force_authenticate(self.cliente_user)
        response = self.client.post(
            '/api/preventa/recomendaciones/',
            {'uso_pretendido': 'Gaming'},
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('presupuesto_max_usd', response.data)

    @patch('preventa.views.recomendar')
    def test_recomendacion_rechaza_presupuesto_nulo(self, mock_recomendar):
        self.client.force_authenticate(self.cliente_user)
        response = self.client.post(
            '/api/preventa/recomendaciones/',
            {
                'uso_pretendido': 'Gaming',
                'presupuesto_max_usd': None,
                'guardar_cotizacion': True,
            },
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('presupuesto_max_usd', response.data)
        mock_recomendar.assert_not_called()

    def test_cliente_puede_cancelar_enviado(self):
        response = self._crear_cotizacion()
        cotizacion_id = response.data['id_cotizacion']
        cpu = self.productos['AMD Ryzen 5 5600']
        stock_inicial = cpu.stock_fisico

        cancelada = self.client.post(
            f'/api/preventa/cotizaciones/{cotizacion_id}/cancelar/',
            format='json',
        )

        self.assertEqual(cancelada.status_code, status.HTTP_200_OK)
        self.assertEqual(
            cancelada.data['estado'], Cotizacion.Estado.CANCELADA
        )
        self.assertEqual(
            cancelada.data['motivo_reversion'],
            'Cancelada por el cliente.',
        )
        self.assertIsNotNone(cancelada.data['fecha_reversion'])
        cpu.refresh_from_db()
        self.assertEqual(cpu.stock_fisico, stock_inicial)

    def test_cliente_no_puede_cancelar_cotizacion_ajena(self):
        response = self._crear_cotizacion()
        cotizacion_id = response.data['id_cotizacion']
        otro_user = User.objects.create_user(
            username='otro_cliente',
            password='ClaveSegura123',
        )
        asignar_rol(otro_user, Rol.CLIENTE)
        Cliente.objects.create(usuario=otro_user, nombre='Otro Cliente')
        self.client.force_authenticate(otro_user)

        cancelada = self.client.post(
            f'/api/preventa/cotizaciones/{cotizacion_id}/cancelar/',
            format='json',
        )

        self.assertEqual(cancelada.status_code, status.HTTP_404_NOT_FOUND)

    def test_cliente_no_puede_cancelar_compra_finalizada(self):
        response = self._crear_cotizacion()
        cotizacion_id = response.data['id_cotizacion']
        cpu = self.productos['AMD Ryzen 5 5600']
        stock_tras_crear = cpu.stock_fisico

        self.client.force_authenticate(self.ventas_user)
        self.client.post(
            f'/api/preventa/cotizaciones/{cotizacion_id}/convertir/',
            format='json',
        )
        cpu.refresh_from_db()
        stock_convertido = cpu.stock_fisico

        self.client.force_authenticate(self.cliente_user)
        cancelada = self.client.post(
            f'/api/preventa/cotizaciones/{cotizacion_id}/cancelar/',
            format='json',
        )

        self.assertEqual(cancelada.status_code, status.HTTP_400_BAD_REQUEST)
        cotizacion = Cotizacion.objects.get(pk=cotizacion_id)
        self.assertEqual(
            cotizacion.estado, Cotizacion.Estado.COMPRA_FINALIZADA
        )
        self.assertTrue(cotizacion.stock_descontado)
        cpu.refresh_from_db()
        self.assertEqual(cpu.stock_fisico, stock_convertido)
        self.assertLess(stock_convertido, stock_tras_crear)

    def test_no_se_puede_cancelar_dos_veces(self):
        response = self._crear_cotizacion()
        cotizacion_id = response.data['id_cotizacion']
        self.client.force_authenticate(self.cliente_user)
        self.client.post(
            f'/api/preventa/cotizaciones/{cotizacion_id}/cancelar/',
            format='json',
        )

        segunda = self.client.post(
            f'/api/preventa/cotizaciones/{cotizacion_id}/cancelar/',
            format='json',
        )

        self.assertEqual(segunda.status_code, status.HTTP_400_BAD_REQUEST)

    def test_ventas_puede_cancelar_enviado(self):
        response = self._crear_cotizacion()
        cotizacion_id = response.data['id_cotizacion']

        self.client.force_authenticate(self.ventas_user)
        cancelada = self.client.post(
            f'/api/preventa/cotizaciones/{cotizacion_id}/cancelar/',
            format='json',
        )

        self.assertEqual(cancelada.status_code, status.HTTP_200_OK)
        self.assertEqual(cancelada.data['estado'], Cotizacion.Estado.CANCELADA)
        self.assertEqual(
            cancelada.data['motivo_reversion'], 'Cancelada por el equipo.'
        )

    def test_admin_puede_cancelar_enviado(self):
        response = self._crear_cotizacion()
        cotizacion_id = response.data['id_cotizacion']

        self.client.force_authenticate(self.admin_user)
        cancelada = self.client.post(
            f'/api/preventa/cotizaciones/{cotizacion_id}/cancelar/',
            format='json',
        )

        self.assertEqual(cancelada.status_code, status.HTTP_200_OK)
        self.assertEqual(cancelada.data['estado'], Cotizacion.Estado.CANCELADA)

    def test_cancelada_no_se_puede_convertir(self):
        response = self._crear_cotizacion()
        cotizacion_id = response.data['id_cotizacion']
        self.client.force_authenticate(self.cliente_user)
        self.client.post(
            f'/api/preventa/cotizaciones/{cotizacion_id}/cancelar/',
            format='json',
        )

        self.client.force_authenticate(self.ventas_user)
        convertida = self.client.post(
            f'/api/preventa/cotizaciones/{cotizacion_id}/convertir/',
            format='json',
        )

        self.assertEqual(convertida.status_code, status.HTTP_400_BAD_REQUEST)
        cotizacion = Cotizacion.objects.get(pk=cotizacion_id)
        self.assertEqual(cotizacion.estado, Cotizacion.Estado.CANCELADA)

    def test_cancelada_no_se_puede_revertir(self):
        response = self._crear_cotizacion()
        cotizacion_id = response.data['id_cotizacion']
        self.client.force_authenticate(self.cliente_user)
        self.client.post(
            f'/api/preventa/cotizaciones/{cotizacion_id}/cancelar/',
            format='json',
        )

        self.client.force_authenticate(self.admin_user)
        revertida = self.client.post(
            f'/api/preventa/cotizaciones/{cotizacion_id}/revertir/',
            {'motivo_reversion': 'Intento de revertir una cancelada'},
            format='json',
        )

        self.assertEqual(revertida.status_code, status.HTTP_400_BAD_REQUEST)
        cotizacion = Cotizacion.objects.get(pk=cotizacion_id)
        self.assertEqual(cotizacion.estado, Cotizacion.Estado.CANCELADA)

    def test_staff_crea_cliente_valida_nombre_y_telefono(self):
        self.client.force_authenticate(self.ventas_user)
        invalido = self.client.post(
            '/api/preventa/clientes/',
            {'nombre': 'Cliente 1', 'telefono': '0414-abc'},
            format='json',
        )
        self.assertEqual(invalido.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('nombre', invalido.data)
        self.assertIn('telefono', invalido.data)

        valido = self.client.post(
            '/api/preventa/clientes/',
            {'nombre': 'María López', 'telefono': '+58 412-0000000'},
            format='json',
        )
        self.assertEqual(valido.status_code, status.HTTP_201_CREATED)
        self.assertEqual(valido.data['nombre'], 'María López')
        self.assertEqual(valido.data['telefono'], '584120000000')


class DisponibilidadReservaTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        crear_roles_por_defecto()
        cls.categoria = Categoria.objects.create(
            nombre='GPUs Reserva', slug='gpus-reserva', orden=1
        )
        cls.producto = Producto.objects.create(
            categoria=cls.categoria,
            nombre_producto='GPU Última Unidad',
            precio_usd=Decimal('100.00'),
            stock_fisico=1,
            disponible=True,
        )

        cls.cliente_a = cls._cliente('cli_a', 'a@example.com', 'Cliente Uno')
        cls.cliente_b = cls._cliente('cli_b', 'b@example.com', 'Cliente Dos')

    @classmethod
    def _cliente(cls, username, email, nombre):
        user = User.objects.create_user(
            username=username, email=email, password='ClaveSegura123'
        )
        asignar_rol(user, Rol.CLIENTE)
        Cliente.objects.create(usuario=user, nombre=nombre)
        return user

    def _crear_cotizacion(self, user):
        self.client.force_authenticate(user)
        return self.client.post(
            '/api/preventa/cotizaciones/',
            {
                'uso_pretendido': 'Gaming',
                'items': [
                    {
                        'producto_id': self.producto.id_producto,
                        'cantidad': 1,
                    }
                ],
            },
            format='json',
        )

    def _estado_en_api(self):
        self.client.credentials()
        response = self.client.get(
            f'/api/catalogo/productos/{self.producto.id_producto}/'
        )
        return response.data

    def test_sin_reserva_estado_disponible(self):
        datos = self._estado_en_api()
        self.assertEqual(datos['estado_disponibilidad'], DISPONIBLE)
        self.assertTrue(datos['disponible'])

    def test_reserva_bloquea_ultima_unidad(self):
        primera = self._crear_cotizacion(self.cliente_a)
        self.assertEqual(primera.status_code, status.HTTP_201_CREATED)
        self.assertEqual(primera.data['estado'], Cotizacion.Estado.ENVIADO)

        segunda = self._crear_cotizacion(self.cliente_b)
        self.assertEqual(segunda.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('stock libre', str(segunda.data))

    def test_reserva_marca_consultar_disponibilidad(self):
        self._crear_cotizacion(self.cliente_a)

        datos = self._estado_en_api()
        self.assertEqual(datos['estado_disponibilidad'], CONSULTAR)
        self.assertFalse(datos['disponible'])

    def test_cancelar_libera_reserva(self):
        primera = self._crear_cotizacion(self.cliente_a)
        cotizacion_id = primera.data['id_cotizacion']
        self.client.force_authenticate(self.cliente_a)
        cancelada = self.client.post(
            f'/api/preventa/cotizaciones/{cotizacion_id}/cancelar/',
            format='json',
        )
        self.assertEqual(cancelada.status_code, status.HTTP_200_OK)

        nueva = self._crear_cotizacion(self.cliente_b)
        self.assertEqual(nueva.status_code, status.HTTP_201_CREATED)
        datos = self._estado_en_api()
        self.assertEqual(datos['estado_disponibilidad'], CONSULTAR)

    def test_reserva_expira_por_ttl(self):
        primera = self._crear_cotizacion(self.cliente_a)
        Cotizacion.objects.filter(pk=primera.data['id_cotizacion']).update(
            fecha_creacion=timezone.now() - timedelta(hours=48)
        )

        datos = self._estado_en_api()
        self.assertEqual(datos['estado_disponibilidad'], DISPONIBLE)
        nueva = self._crear_cotizacion(self.cliente_b)
        self.assertEqual(nueva.status_code, status.HTTP_201_CREATED)

    def test_disponibilidad_action_devuelve_consultar(self):
        self._crear_cotizacion(self.cliente_a)
        self.client.credentials()
        response = self.client.get(
            f'/api/catalogo/productos/{self.producto.id_producto}/disponibilidad/'
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['estado_disponibilidad'], CONSULTAR)
        self.assertFalse(response.data['disponible'])

    def test_filtro_disponible_excluye_reservado(self):
        self._crear_cotizacion(self.cliente_a)
        self.client.credentials()
        response = self.client.get('/api/catalogo/productos/?disponible=true')

        ids = [item['id_producto'] for item in response.data['results']]
        self.assertNotIn(self.producto.id_producto, ids)

    def test_service_unidades_reservadas(self):
        self._crear_cotizacion(self.cliente_a)
        reservadas = unidades_reservadas_por_producto([self.producto.id_producto])
        self.assertEqual(reservadas.get(self.producto.id_producto), 1)

        anotado = con_disponibilidad(
            Producto.objects.filter(pk=self.producto.id_producto)
        ).first()
        self.assertEqual(anotado.unidades_libres, 0)
        self.assertEqual(anotado.estado_disponibilidad, CONSULTAR)

