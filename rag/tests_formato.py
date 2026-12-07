from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase
from rest_framework import status
from rest_framework.test import APITestCase

from preventa.models import Cliente
from catalogo.models import Categoria, Producto
from usuarios.roles import Rol, asignar_rol, crear_roles_por_defecto

from .services.chat import _formatear_recomendacion
from .services.formato import normalizar_markdown
from .services.guardrails import sanitizar_respuesta
from .services.llm import GeminiError

User = get_user_model()


class NormalizarMarkdownTests(SimpleTestCase):
    def test_remueve_negritas_y_codigos(self):
        self.assertEqual(
            normalizar_markdown('La **GPU** y __la RAM__ van en `DDR4`'),
            'La GPU y la RAM van en DDR4',
        )

    def test_encabezados_a_texto_plano(self):
        self.assertEqual(
            normalizar_markdown('# Recomendación\nTexto normal'),
            'Recomendación\nTexto normal',
        )

    def test_listas_a_vineta(self):
        self.assertEqual(
            normalizar_markdown('- opción a\n* opción b\n1. opción c'),
            '• opción a\n• opción b\n• opción c',
        )

    def test_enlaces_conservan_texto(self):
        self.assertEqual(
            normalizar_markdown('Mira [esta GPU](https://example.com/gpu).'),
            'Mira esta GPU.',
        )

    def test_conserva_saltos_de_linea(self):
        self.assertEqual(
            normalizar_markdown('uno\n\ndos\n\n\n\n\ntres'),
            'uno\n\ndos\n\ntres',
        )

    def test_separadores_horizontales_se_eliminan(self):
        self.assertEqual(
            normalizar_markdown('intro\n---\ncierre'),
            'intro\ncierre',
        )

    def test_no_toca_underscores_intra_palabra(self):
        self.assertEqual(
            normalizar_markdown('modelo mi_producto_v2 listo'),
            'modelo mi_producto_v2 listo',
        )

    def test_texto_vacio(self):
        self.assertEqual(normalizar_markdown(''), '')
        self.assertEqual(normalizar_markdown(None), '')


class SanitizarConservaSaltosTests(SimpleTestCase):
    def test_doble_salto_se_conserva(self):
        self.assertIn(
            '\n\n',
            sanitizar_respuesta('primera línea\n\nsegunda línea'),
        )

    def test_salto_excesivo_se_reduce(self):
        self.assertEqual(
            sanitizar_respuesta('a\n\n\n\n\nb'),
            'a\n\nb',
        )

    def test_espacios_dobles_se_colapsan(self):
        self.assertEqual(
            sanitizar_respuesta('texto   con    espacios'),
            'texto con espacios',
        )


class FormatearRecomendacionTests(SimpleTestCase):
    def test_componentes_vinetas_sin_precios_unitarios(self):
        resultado = {
            'seleccion': [
                {
                    'producto': SimpleNamespace(
                        nombre_producto='CPU X', precio_usd='100.00'
                    ),
                    'cantidad': 1,
                },
                {
                    'producto': SimpleNamespace(
                        nombre_producto='GPU Y', precio_usd='200.00'
                    ),
                    'cantidad': 1,
                },
            ],
            'total': 300.0,
            'explicacion': '**Equipo** equilibrado para 1080p',
            'advertencias': [],
            'tipo_equipo': 'componentes',
        }

        respuesta = _formatear_recomendacion(resultado)

        self.assertIn('• CPU X', respuesta)
        self.assertIn('• GPU Y', respuesta)
        self.assertIn('Total: $300.00 USD', respuesta)
        self.assertNotIn('- CPU', respuesta)
        self.assertNotIn('**', respuesta)
        self.assertNotIn('WhatsApp', respuesta)

    def test_equipo_una_linea_con_precio_sin_advertencia_generica(self):
        resultado = {
            'seleccion': [
                {
                    'producto': SimpleNamespace(
                        nombre_producto='Laptop X', precio_usd='899.00'
                    ),
                    'cantidad': 1,
                }
            ],
            'total': 899.0,
            'explicacion': 'Ideal para gaming.',
            'advertencias': [
                'Disponibilidad final sujeta a verificación con un asesor.'
            ],
            'tipo_equipo': 'laptop',
        }

        respuesta = _formatear_recomendacion(resultado)

        self.assertEqual(
            respuesta,
            'Te sugiero:\n• Laptop X — $899.00 USD\nTotal: $899.00 USD',
        )


class ChatFormatoIntegracionTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        crear_roles_por_defecto()
        cls.user = User.objects.create_user(
            username='cliente_formato',
            password='ClaveSegura123',
        )
        asignar_rol(cls.user, Rol.CLIENTE)
        cls.cliente = Cliente.objects.create(
            usuario=cls.user,
            nombre='Cliente Formato',
        )
        cls.categoria = Categoria.objects.create(
            nombre='Tarjetas de Video',
            slug='gpu-formato',
            orden=1,
        )
        cls.producto = Producto.objects.create(
            categoria=cls.categoria,
            nombre_producto='RTX 4060 Founders',
            precio_usd='300.00',
            stock_fisico=3,
            disponible=True,
            resumen='Tarjeta gráfica tope de gama',
            especificaciones={'gpu': 'RTX 4060'},
        )

    def _consultar(self, pregunta):
        return self.client.post(
            '/api/rag/consultar/',
            {'pregunta': pregunta},
            format='json',
        )

    def test_llm_error_con_productos_sin_dump_interno(self):
        producto = self.producto

        with patch(
            'rag.services.chat.detectar_consulta_catalogo',
            return_value={'categorias': []},
        ), patch(
            'rag.services.chat.buscar_demanda_insatisfecha',
            return_value=None,
        ), patch(
            'rag.services.chat.buscar_productos_catalogo',
            return_value=[producto],
        ), patch(
            'rag.services.chat.buscar_contexto',
            return_value=[],
        ), patch(
            'rag.services.chat.generar_texto',
            side_effect=GeminiError('sin IA'),
        ):
            self.client.force_authenticate(self.user)
            response = self._consultar('¿Tienen la RTX 4060?')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['guardrail'], 'llm_error')
        self.assertIn('RTX 4060 Founders', response.data['respuesta'])
        self.assertIn('•', response.data['respuesta'])
        self.assertNotIn('[CATALOGO]', response.data['respuesta'])
        self.assertNotIn('Especificaciones:', response.data['respuesta'])

    def test_llm_error_con_documentos_sin_dump_interno(self):
        documento = {
            'id_documento': 1,
            'titulo': 'Fuentes ATX',
            'tipo_doc': 'HARDWARE',
            'contenido': 'Una fuente debe tener 80 Plus.',
            'distancia': 0.2,
        }

        with patch(
            'rag.services.chat.detectar_consulta_catalogo',
            return_value=None,
        ), patch(
            'rag.services.chat.buscar_productos_catalogo',
            return_value=[],
        ), patch(
            'rag.services.chat.buscar_contexto',
            return_value=[documento],
        ), patch(
            'rag.services.chat.generar_texto',
            side_effect=GeminiError('sin IA'),
        ):
            self.client.force_authenticate(self.user)
            response = self._consultar('¿Qué fuente compro?')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['guardrail'], 'llm_error')
        self.assertNotIn('[HARDWARE]', response.data['respuesta'])
        self.assertNotIn('datos más relevantes', response.data['respuesta'])
        self.assertIn('WhatsApp', response.data['respuesta'])

    def test_respuesta_del_llm_sale_sin_markdown(self):
        documento = {
            'id_documento': 1,
            'titulo': 'GPU',
            'tipo_doc': 'HARDWARE',
            'contenido': 'Referencia técnica.',
            'distancia': 0.2,
        }

        with patch(
            'rag.services.chat.detectar_consulta_catalogo',
            return_value=None,
        ), patch(
            'rag.services.chat.buscar_productos_catalogo',
            return_value=[],
        ), patch(
            'rag.services.chat.buscar_contexto',
            return_value=[documento],
        ), patch(
            'rag.services.chat.generar_texto',
            return_value=(
                '**Opciones:**\n- Gama alta: RTX 4060\n'
                '# Nota\nUsa `DDR4` en la RAM.'
            ),
        ):
            self.client.force_authenticate(self.user)
            response = self._consultar('¿Qué GPU me conviene?')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        respuesta = response.data['respuesta']
        self.assertNotIn('**', respuesta)
        self.assertNotIn('# Nota', respuesta)
        self.assertNotIn('`', respuesta)
        self.assertIn('• Gama alta: RTX 4060', respuesta)
