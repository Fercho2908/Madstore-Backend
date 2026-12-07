from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase
from rest_framework import status
from rest_framework.test import APITestCase

from catalogo.models import Categoria, Producto
from preventa.models import Cliente
from usuarios.roles import Rol, asignar_rol, crear_roles_por_defecto

from .services.chat import _contexto_sesion

User = get_user_model()


def _resultado(tipo='laptop', producto=None):
    producto = producto or SimpleNamespace(
        id_producto=0,
        nombre_producto='Laptop Gamer X',
        precio_usd='999.00',
    )
    return {
        'seleccion': [{'producto': producto, 'cantidad': 1, 'motivo': ''}],
        'total': float(producto.precio_usd),
        'compatibilidad': {'compatible': True, 'errores': [], 'advertencias': []},
        'explicacion': '',
        'confianza': 'alta',
        'advertencias': [
            'Disponibilidad final sujeta a verificación con un asesor.'
        ],
        'origen': 'IA',
        'modelo': 'deepseek-test',
        'prompt_version': 'recomendacion-v2',
        'intentos': 1,
        'fallback': False,
        'tipo_equipo': tipo,
    }


class ContextoSesionUnitTests(SimpleTestCase):
    def test_cliente_sin_sesion(self):
        self.assertEqual(
            _contexto_sesion(cliente=None, sesion_id=None),
            {'tipo_equipo': None, 'uso_pretendido': None, 'presupuesto_max_usd': None},
        )


class ContextoSesionChatTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        crear_roles_por_defecto()
        cls.user = User.objects.create_user(
            username='cliente_ctx',
            password='ClaveSegura123',
        )
        asignar_rol(cls.user, Rol.CLIENTE)
        cls.cliente = Cliente.objects.create(
            usuario=cls.user,
            nombre='Cliente Ctx',
        )
        cls.categoria = Categoria.objects.create(
            nombre='Laptops Ctx', slug='laptops-ctx', orden=1
        )
        cls.producto = Producto.objects.create(
            categoria=cls.categoria,
            nombre_producto='Laptop Gamer X',
            precio_usd='999.00',
            stock_fisico=3,
            disponible=True,
            especificaciones={'tipo_componente': 'equipo', 'tipo_equipo': 'laptop'},
        )

    def setUp(self):
        self.client.force_authenticate(self.user)

    def _consultar(self, pregunta, sesion_id=None):
        payload = {'pregunta': pregunta}
        if sesion_id:
            payload['sesion_id'] = str(sesion_id)
        return self.client.post('/api/rag/consultar/', payload, format='json')

    def test_hereda_tipo_y_aumenta_presupuesto(self):
        with patch(
            'rag.services.chat.recomendar', return_value=_resultado('laptop', self.producto)
        ) as mock_rec:
            primera = self._consultar(
                'Recomiéndame una laptop gaming con presupuesto 800'
            )

        self.assertEqual(primera.status_code, status.HTTP_200_OK)
        self.assertEqual(mock_rec.call_args.kwargs['tipo_equipo'], 'laptop')
        self.assertEqual(
            mock_rec.call_args.kwargs['presupuesto_max_usd'], '800'
        )
        sesion_id = primera.data['sesion_id']

        with patch(
            'rag.services.chat.recomendar', return_value=_resultado('laptop', self.producto)
        ) as mock_rec2:
            segunda = self._consultar('tengo más presupuesto', sesion_id)

        self.assertEqual(segunda.status_code, status.HTTP_200_OK)
        self.assertEqual(mock_rec2.call_args.kwargs['tipo_equipo'], 'laptop')
        self.assertEqual(
            mock_rec2.call_args.kwargs['presupuesto_max_usd'], '1040'
        )

    def test_cambio_explicito_de_tipo_hereda_presupuesto(self):
        with patch(
            'rag.services.chat.recomendar',
            return_value=_resultado('laptop', self.producto),
        ):
            primera = self._consultar(
                'Recomiéndame una laptop gaming con presupuesto 800'
            )
        sesion_id = primera.data['sesion_id']

        with patch(
            'rag.services.chat.recomendar',
            return_value=_resultado('escritorio', self.producto),
        ) as mock_rec2:
            segunda = self._consultar(
                'otra recomendación, ahora una pc de escritorio '
                'con mi presupuesto',
                sesion_id,
            )

        self.assertEqual(segunda.status_code, status.HTTP_200_OK)
        self.assertEqual(mock_rec2.call_args.kwargs['tipo_equipo'], 'escritorio')
        self.assertEqual(
            mock_rec2.call_args.kwargs['presupuesto_max_usd'], '800'
        )

    def test_sesion_nueva_no_hereda(self):
        with patch('rag.services.chat.recomendar', return_value=_resultado('laptop', self.producto)):
            self._consultar('Recomiéndame una laptop gaming con presupuesto 800')

        with patch(
            'rag.services.chat.recomendar',
            return_value=_resultado('auto', self.producto),
        ) as mock_rec:
            respuesta = self._consultar('recomiéndame algo para gaming')

        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        self.assertEqual(mock_rec.call_args.kwargs['tipo_equipo'], 'auto')
        self.assertIsNone(mock_rec.call_args.kwargs['presupuesto_max_usd'])

    def test_contexto_guardado_en_metadata(self):
        with patch('rag.services.chat.recomendar', return_value=_resultado('laptop', self.producto)):
            respuesta = self._consultar(
                'Recomiéndame una laptop gaming con presupuesto 800'
            )

        contexto = respuesta.data['metadata']['contexto']
        self.assertEqual(contexto['tipo_equipo'], 'laptop')
        self.assertEqual(contexto['uso_pretendido'], 'Gaming')
        self.assertEqual(contexto['presupuesto_max_usd'], '800')
