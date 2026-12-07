from unittest.mock import patch

from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.test import APITestCase

from catalogo.models import Categoria, Producto
from preventa.models import Cliente
from usuarios.roles import Rol, asignar_rol, crear_roles_por_defecto

from .services.catalogo_contexto import detectar_consulta_catalogo

User = get_user_model()


def _resultado_recomendacion(producto):
    return {
        'seleccion': [
            {'producto': producto, 'cantidad': 1, 'motivo': 'Coincide con la solicitud.'}
        ],
        'total': float(producto.precio_usd),
        'compatibilidad': {
            'compatible': True,
            'errores': [],
            'advertencias': [],
        },
        'explicacion': 'Opción disponible.',
        'confianza': 'alta',
        'advertencias': [],
        'origen': 'IA',
        'modelo': 'deepseek-test',
        'prompt_version': 'recomendacion-v2',
        'intentos': 1,
        'fallback': False,
        'tipo_equipo': 'laptop',
    }


class ChatTipoProductoTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        crear_roles_por_defecto()
        cls.user = User.objects.create_user(
            username='cliente_tipo_chat',
            password='ClaveSegura123',
        )
        asignar_rol(cls.user, Rol.CLIENTE)
        cls.cliente = Cliente.objects.create(
            usuario=cls.user,
            nombre='Cliente Tipo',
        )
        cls.cat_laptop = Categoria.objects.create(nombre='Laptops')
        cls.cat_cpu = Categoria.objects.create(nombre='Procesadores')
        cls.laptop = Producto.objects.create(
            categoria=cls.cat_laptop,
            nombre_producto='Laptop Chat Gaming',
            precio_usd='999.00',
            stock_fisico=3,
            disponible=True,
            resumen='Laptop gaming con gráficos dedicados.',
            especificaciones={
                'tipo_componente': 'equipo',
                'tipo_equipo': 'laptop',
                'cpu': 'Core i7',
                'gpu': 'RTX 4060',
                'ram': '16 GB',
            },
        )
        cls.cpu = Producto.objects.create(
            categoria=cls.cat_cpu,
            nombre_producto='CPU Desktop Chat',
            precio_usd='200.00',
            stock_fisico=5,
            disponible=True,
            especificaciones={'tipo_componente': 'cpu'},
        )

    def setUp(self):
        self.client.force_authenticate(self.user)

    @patch('rag.services.chat.recomendar')
    def test_recomendacion_laptop_no_usa_armador_desktop(self, mock_recomendar):
        mock_recomendar.return_value = _resultado_recomendacion(self.laptop)

        response = self.client.post(
            '/api/rag/consultar/',
            {'pregunta': 'Recomienda una laptop gaming con presupuesto 1000'},
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(mock_recomendar.call_args.kwargs['tipo_equipo'], 'laptop')
        self.assertIn('Laptop Chat Gaming', response.data['respuesta'])
        self.assertNotIn('CPU Desktop Chat', response.data['respuesta'])
        self.assertEqual(response.data['metadata']['tipo_equipo'], 'laptop')

    @patch('rag.services.chat.generar_texto')
    @patch('rag.services.chat.buscar_contexto')
    def test_catalogo_laptop_no_incluye_componentes_desktop(
        self, mock_buscar_contexto, mock_generar_texto
    ):
        mock_buscar_contexto.return_value = []
        mock_generar_texto.return_value = (
            'Tenemos Laptop Chat Gaming por $999.00 USD. '
            'Disponibilidad sujeta a verificación con un asesor.'
        )

        response = self.client.post(
            '/api/rag/consultar/',
            {'pregunta': '¿Qué laptops disponibles tienen?'},
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        prompt = mock_generar_texto.call_args.kwargs['prompt']
        self.assertIn('Laptop Chat Gaming', prompt)
        self.assertNotIn('CPU Desktop Chat', prompt)
        system_instruction = mock_generar_texto.call_args.kwargs['system_instruction']
        self.assertIn('ofrece solo productos de', system_instruction)
        self.assertIn('categoría Laptops', system_instruction)
        self.assertEqual(
            mock_buscar_contexto.call_args.kwargs.get('excluir_tipos'),
            ('HARDWARE', 'REGLA'),
        )

    @patch('rag.services.chat.generar_texto')
    @patch('rag.services.chat.buscar_contexto')
    def test_catalogo_pc_escritorio_incluye_reglas_excluye_hardware(
        self, mock_buscar_contexto, mock_generar_texto
    ):
        cat_pc = Categoria.objects.create(nombre='PC de Escritorio')
        Producto.objects.create(
            categoria=cat_pc,
            nombre_producto='PC Escritorio Chat',
            precio_usd='800.00',
            stock_fisico=2,
            disponible=True,
            especificaciones={'tipo_componente': 'equipo', 'tipo_equipo': 'escritorio'},
        )
        mock_buscar_contexto.return_value = []
        mock_generar_texto.return_value = 'Tenemos PC Escritorio Chat.'

        response = self.client.post(
            '/api/rag/consultar/',
            {'pregunta': '¿Qué PC de escritorio prearmada tienen disponible?'},
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            mock_buscar_contexto.call_args.kwargs.get('excluir_tipos'),
            ('HARDWARE',),
        )
        prompt = mock_generar_texto.call_args.kwargs['prompt']
        self.assertIn('PC Escritorio Chat', prompt)

    @patch('rag.services.chat.buscar_contexto')
    def test_armar_pc_componentes_no_excluye_docs(self, mock_buscar_contexto):
        mock_buscar_contexto.return_value = []
        with patch('rag.services.chat.recomendar') as mock_recomendar:
            mock_recomendar.return_value = _resultado_recomendacion(self.laptop)
            mock_recomendar.return_value['tipo_equipo'] = 'componentes'
            response = self.client.post(
                '/api/rag/consultar/',
                {'pregunta': 'Quiero armar una PC gamer con 1000 usd'},
                format='json',
            )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        mock_buscar_contexto.assert_not_called()

    def test_deteccion_catalogo_no_usa_pc_dentro_de_opciones(self):
        self.assertIsNone(detectar_consulta_catalogo('opciones de pago'))
        self.assertEqual(
            detectar_consulta_catalogo('¿Tienen laptops gaming?')['categorias'],
            ['laptop'],
        )
