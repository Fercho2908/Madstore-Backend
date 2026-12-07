import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from rest_framework import status
from rest_framework.test import APITestCase

from catalogo.models import Categoria, Producto
from usuarios.roles import Rol, asignar_rol, crear_roles_por_defecto

from .models import Cliente
from .services.intencion_producto import resolver_tipo_equipo
from .services.recomendaciones import RecomendacionError, recomendar

User = get_user_model()


def _respuesta_ia(seleccion, explicacion='Opción disponible.'):
    contenido = json.dumps({
        'seleccion': seleccion,
        'explicacion': explicacion,
        'confianza': 'alta',
        'advertencias': [],
    })
    return SimpleNamespace(
        choices=[SimpleNamespace(
            message=SimpleNamespace(content=contenido, reasoning_content=''),
            finish_reason='stop',
        )]
    )


class TipoEquipoRecomendacionTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        crear_roles_por_defecto()
        call_command('seed_catalogo', verbosity=0)
        cls.user = User.objects.create_user(
            username='cliente_tipo_equipo',
            password='ClaveSegura123',
        )
        asignar_rol(cls.user, Rol.CLIENTE)
        cls.cliente = Cliente.objects.create(
            usuario=cls.user,
            nombre='Cliente Tipo',
            telefono='04140000001',
        )
        cls.cat_laptop = Categoria.objects.create(
            nombre='Laptops', descripcion='Laptops disponibles.'
        )
        cls.laptop = Producto.objects.create(
            categoria=cls.cat_laptop,
            nombre_producto='Laptop Test Pro',
            precio_usd='700.00',
            stock_fisico=2,
            disponible=True,
            resumen='Laptop para estudio y gaming.',
            especificaciones={
                'tipo_componente': 'equipo',
                'tipo_equipo': 'laptop',
                'cpu': 'Core i5',
                'gpu': 'RTX 3050',
                'ram': '16 GB',
                'almacenamiento': '512 GB SSD',
                'pantalla': '15.6 pulgadas',
            },
        )
        cls.cpu = Producto.objects.get(nombre_producto='AMD Ryzen 5 5600')

    def _cliente_ia(self, respuesta):
        create = MagicMock(return_value=respuesta)
        client = SimpleNamespace(
            chat=SimpleNamespace(completions=SimpleNamespace(create=create))
        )
        return client

    def test_inferencia_tipo_equipo(self):
        self.assertEqual(resolver_tipo_equipo('auto', 'recomienda una laptop'), 'laptop')
        self.assertEqual(
            resolver_tipo_equipo('auto', 'quiero una pc de escritorio'), 'escritorio'
        )
        self.assertEqual(
            resolver_tipo_equipo('auto', 'armar una pc con ryzen 5'), 'componentes'
        )
        self.assertEqual(
            resolver_tipo_equipo('auto', 'quiero algo para estudiar'), 'auto'
        )
        self.assertEqual(resolver_tipo_equipo('laptop', 'armar pc'), 'laptop')

    @patch('preventa.services.recomendaciones._get_client')
    def test_recomienda_laptop_sin_componentes(self, mock_get_client):
        respuesta = _respuesta_ia([
            {'producto_id': self.laptop.id_producto, 'cantidad': 1, 'motivo': 'Cumple el uso.'}
        ])
        mock_get_client.return_value = self._cliente_ia(respuesta)

        resultado = recomendar(
            uso_pretendido='Estudios',
            presupuesto_max_usd='900.00',
            notas='Recomiéndame una laptop para estudiar',
            tipo_equipo='auto',
        )

        self.assertEqual(resultado['tipo_equipo'], 'laptop')
        self.assertEqual(resultado['seleccion'][0]['producto'], self.laptop)
        prompt = mock_get_client.return_value.chat.completions.create.call_args.kwargs[
            'messages'
        ][1]['content']
        self.assertIn('recomendar laptops', prompt)
        self.assertIn('Laptop Test Pro', prompt)
        self.assertNotIn('Debes armar una configuración', prompt)

    @patch('preventa.services.recomendaciones._get_client')
    def test_modo_auto_ve_componentes_laptops_y_otros(self, mock_get_client):
        respuesta = _respuesta_ia([
            {'producto_id': self.laptop.id_producto, 'cantidad': 1, 'motivo': 'Mejor opción.'}
        ])
        mock_get_client.return_value = self._cliente_ia(respuesta)

        resultado = recomendar(
            uso_pretendido='Estudios',
            presupuesto_max_usd='900.00',
            notas='Quiero una recomendación para estudiar',
            tipo_equipo='auto',
        )

        self.assertEqual(resultado['tipo_equipo'], 'laptop')
        prompt = mock_get_client.return_value.chat.completions.create.call_args.kwargs[
            'messages'
        ][1]['content']
        self.assertIn('"cpu"', prompt)
        self.assertIn('"equipos"', prompt)
        self.assertIn('"otros"', prompt)
        self.assertIn('Laptop Test Pro', prompt)

    @patch('preventa.services.recomendaciones._get_client')
    def test_rechaza_componentes_cuando_pide_laptop(self, mock_get_client):
        respuesta = _respuesta_ia([
            {'producto_id': self.cpu.id_producto, 'cantidad': 1, 'motivo': 'Componente.'}
        ])
        mock_get_client.return_value = self._cliente_ia(respuesta)
        with self.assertRaises(RecomendacionError):
            recomendar(
                uso_pretendido='Gaming',
                presupuesto_max_usd='1000.00',
                notas='laptop gaming',
                tipo_equipo='auto',
            )

    @patch('preventa.services.recomendaciones._get_client')
    def test_valida_stock_en_equipo(self, mock_get_client):
        respuesta = _respuesta_ia([
            {'producto_id': self.laptop.id_producto, 'cantidad': 5, 'motivo': 'Cinco.'}
        ])
        mock_get_client.return_value = self._cliente_ia(respuesta)
        with self.assertRaisesMessage(RecomendacionError, 'Stock insuficiente'):
            recomendar(
                uso_pretendido='Estudios',
                presupuesto_max_usd='5000.00',
                notas='una laptop',
                tipo_equipo='auto',
            )

    @patch('preventa.services.recomendaciones._get_client')
    def test_api_devuelve_laptop_en_formato_actual(self, mock_get_client):
        respuesta = _respuesta_ia([
            {'producto_id': self.laptop.id_producto, 'cantidad': 1, 'motivo': 'Disponible.'}
        ])
        mock_get_client.return_value = self._cliente_ia(respuesta)
        self.client.force_authenticate(self.user)

        response = self.client.post(
            '/api/preventa/recomendaciones/',
            {
                'uso_pretendido': 'Estudios',
                'presupuesto_max_usd': '900.00',
                'notas': 'Busco una laptop para clases',
            },
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data['componentes']), 1)
        item = response.data['componentes'][0]
        self.assertEqual(item['producto_id'], self.laptop.id_producto)
        self.assertEqual(item['categoria'], 'Laptops')
        self.assertEqual(item['tipo'], 'equipo')
        self.assertTrue(response.data['compatible'])

    @patch('preventa.services.recomendaciones._get_client', side_effect=RuntimeError('sin IA'))
    def test_api_mantiene_400_si_falla_ia(self, _mock_get_client):
        self.client.force_authenticate(self.user)
        response = self.client.post(
            '/api/preventa/recomendaciones/',
            {
                'uso_pretendido': 'Estudios',
                'presupuesto_max_usd': '900.00',
                'notas': 'una laptop',
            },
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_compatibilidad_de_equipo_completo_no_pide_componentes(self):
        self.client.force_authenticate(self.user)
        response = self.client.post(
            '/api/preventa/compatibilidad/',
            {'productos': [self.laptop.id_producto]},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data['compatible'])
        self.assertEqual(response.data['errores'], [])
