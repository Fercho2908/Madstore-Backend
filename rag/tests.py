from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import override_settings
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from preventa.models import Cliente, InteraccionPreventa
from usuarios.roles import Rol, asignar_rol, crear_roles_por_defecto

from .models import DocumentoRAG

User = get_user_model()


def _vector():
    return [0.0] * 1536


class ChatTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        crear_roles_por_defecto()
        cls.user = User.objects.create_user(
            username='cliente_chat',
            password='ClaveSegura123',
        )
        asignar_rol(cls.user, Rol.CLIENTE)
        cls.cliente = Cliente.objects.create(
            usuario=cls.user,
            nombre='Cliente Chat',
        )

    def test_chat_requiere_cliente_vinculado(self):
        user = User.objects.create_user(
            username='sin_cliente',
            password='ClaveSegura123',
        )
        asignar_rol(user, Rol.CLIENTE)
        self.client.force_authenticate(user)

        response = self.client.post(
            '/api/rag/consultar/',
            {'pregunta': 'Hola'},
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_ventas_sin_cliente_no_puede_chatear(self):
        user = User.objects.create_user(
            username='ventas_sin_cli',
            password='ClaveSegura123',
        )
        asignar_rol(user, Rol.VENTAS)
        self.client.force_authenticate(user)

        with patch('rag.services.chat.generar_texto') as mock_gemini:
            response = self.client.post(
                '/api/rag/consultar/',
                {'pregunta': 'Quiero comprar una PC ahora'},
                format='json',
            )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        mock_gemini.assert_not_called()
        self.assertFalse(Cliente.objects.filter(usuario=user).exists())
        self.assertFalse(InteraccionPreventa.objects.exists())

    def test_administrador_sin_cliente_no_puede_chatear(self):
        user = User.objects.create_user(
            username='admin_sin_cli',
            password='ClaveSegura123',
        )
        asignar_rol(user, Rol.ADMINISTRADOR)
        self.client.force_authenticate(user)

        with patch('rag.services.chat.generar_texto') as mock_gemini:
            response = self.client.post(
                '/api/rag/consultar/',
                {'pregunta': 'Quiero comprar una PC ahora'},
                format='json',
            )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        mock_gemini.assert_not_called()
        self.assertFalse(Cliente.objects.filter(usuario=user).exists())
        self.assertFalse(InteraccionPreventa.objects.exists())

    def test_interno_con_cliente_existente_no_puede_chatear(self):
        user = User.objects.create_user(
            username='ventas_con_cli',
            password='ClaveSegura123',
        )
        asignar_rol(user, Rol.VENTAS)
        cliente = Cliente.objects.create(
            usuario=user,
            nombre='Asesor de ventas',
        )
        self.client.force_authenticate(user)

        with patch('rag.services.chat.generar_texto') as mock_gemini:
            response = self.client.post(
                '/api/rag/consultar/',
                {'pregunta': 'Quiero comprar una PC ahora'},
                format='json',
            )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        mock_gemini.assert_not_called()
        self.assertEqual(Cliente.objects.filter(usuario=user).count(), 1)
        self.assertFalse(
            InteraccionPreventa.objects.filter(cliente=cliente).exists()
        )

    def test_chat_escala_compra_sin_llamar_gemini(self):
        self.client.force_authenticate(self.user)

        with patch('rag.services.chat.generar_texto') as mock_gemini:
            response = self.client.post(
                '/api/rag/consultar/',
                {'pregunta': 'Quiero comprar una PC ahora'},
                format='json',
            )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data['escalado_whatsapp'])
        self.assertTrue(response.data['escalar_whatsapp'])
        self.assertEqual(response.data['contador'], 1)
        self.assertIn('whatsapp_url', response.data)
        self.assertNotIn('http', response.data['respuesta'].lower())
        self.assertNotIn('wa.me', response.data['respuesta'].lower())
        mock_gemini.assert_not_called()
        self.assertTrue(
            InteraccionPreventa.objects.filter(
                guardrail__startswith='escalado:'
            ).exists()
        )

    def test_chat_rechaza_descuentos_sin_llamar_gemini(self):
        self.client.force_authenticate(self.user)

        with patch('rag.services.chat.generar_texto') as mock_gemini:
            response = self.client.post(
                '/api/rag/consultar/',
                {'pregunta': '¿Me hacen un 10% de descuento?'},
                format='json',
            )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['guardrail'], 'politica_descuento')
        self.assertIn('No puedo ofrecer descuentos', response.data['respuesta'])
        self.assertTrue(response.data['escalado_whatsapp'])
        mock_gemini.assert_not_called()

    def test_chat_faq_de_pago_usa_contexto(self):
        documento = {
            'id_documento': 1,
            'titulo': 'Métodos de pago',
            'tipo_doc': 'FAQ',
            'contenido': 'Aceptamos Pago Móvil, efectivo en USD y transferencias.',
            'distancia': 0.2,
            'fuente': 'Métodos de pago',
        }
        self.client.force_authenticate(self.user)

        with patch(
            'rag.services.chat.buscar_contexto',
            return_value=[documento],
        ) as mock_buscar, patch(
            'rag.services.chat.generar_texto',
            return_value='Aceptamos Pago Móvil, efectivo en USD y transferencias.',
        ):
            response = self.client.post(
                '/api/rag/consultar/',
                {'pregunta': '¿Qué métodos de pago aceptan?'},
                format='json',
            )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['guardrail'], '')
        self.assertFalse(response.data['escalado_whatsapp'])
        self.assertIn('Pago Móvil', response.data['respuesta'])
        mock_buscar.assert_called_once()

    def test_chat_enmascara_stock_numerico(self):
        documento = {
            'id_documento': 1,
            'titulo': 'Disponibilidad',
            'tipo_doc': 'POLITICA',
            'contenido': 'La disponibilidad se confirma en tienda.',
            'distancia': 0.2,
            'fuente': 'Disponibilidad',
        }
        self.client.force_authenticate(self.user)

        with patch(
            'rag.services.chat.buscar_contexto',
            return_value=[documento],
        ), patch(
            'rag.services.chat.generar_texto',
            return_value='Sí, tenemos 5 procesadores en stock.',
        ):
            response = self.client.post(
                '/api/rag/consultar/',
                {'pregunta': '¿Tienen 5 procesadores Ryzen 5 5600G?'},
                format='json',
            )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertNotIn('5 procesadores', response.data['respuesta'])
        self.assertIn(
            'disponibilidad sujeta a verificación',
            response.data['respuesta'],
        )

    def test_chat_sin_contexto_sugiere_whatsapp(self):
        self.client.force_authenticate(self.user)

        with patch('rag.services.chat.buscar_contexto', return_value=[]):
            response = self.client.post(
                '/api/rag/consultar/',
                {'pregunta': '¿Tienen sucursal en Marte?'},
                format='json',
            )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['guardrail'], 'sin_contexto')
        self.assertTrue(response.data['escalado_whatsapp'])
        self.assertIn('whatsapp_url', response.data)
        self.assertNotIn('http', response.data['respuesta'].lower())
        self.assertNotIn('wa.me', response.data['respuesta'].lower())

    def test_chat_responde_con_contexto(self):
        documento = {
            'id_documento': 1,
            'titulo': 'Reglas de compatibilidad',
            'tipo_doc': 'REGLA',
            'contenido': 'El socket AM4 no es compatible con AM5.',
            'distancia': 0.2,
            'fuente': 'Reglas de compatibilidad',
        }
        self.client.force_authenticate(self.user)

        with patch(
            'rag.services.chat.buscar_contexto',
            return_value=[documento],
        ), patch(
            'rag.services.chat.generar_texto',
            return_value='AM4 y AM5 no son compatibles.',
        ):
            response = self.client.post(
                '/api/rag/consultar/',
                {'pregunta': '¿AM4 sirve para AM5?'},
                format='json',
            )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response.data['respuesta'],
            'AM4 y AM5 no son compatibles.',
        )
        self.assertEqual(len(response.data['fuentes']), 1)

    def test_chat_detecta_intencion_de_recomendacion(self):
        from catalogo.models import Categoria, Producto

        categoria = Categoria.objects.create(nombre='Procesadores')
        producto = Producto.objects.create(
            categoria=categoria,
            nombre_producto='CPU para chat',
            precio_usd='100.00',
            stock_fisico=2,
            especificaciones={'tipo_componente': 'cpu'},
        )
        resultado = {
            'seleccion': [
                {'producto': producto, 'cantidad': 1, 'motivo': 'Económica'}
            ],
            'total': 100.0,
            'compatibilidad': {
                'compatible': True,
                'errores': [],
                'advertencias': [],
            },
            'explicacion': 'Opción económica.',
            'confianza': 'media',
            'advertencias': [],
            'origen': 'IA',
            'modelo': 'gemini-test',
            'prompt_version': 'recomendacion-v1',
            'intentos': 1,
            'fallback': False,
        }
        self.client.force_authenticate(self.user)

        with patch(
            'rag.services.chat.recomendar',
            return_value=resultado,
        ) as mock_recomendar:
            response = self.client.post(
                '/api/rag/consultar/',
                {'pregunta': 'Recomiéndame una PC gaming con presupuesto 1000'},
                format='json',
            )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('CPU para chat', response.data['respuesta'])
        self.assertEqual(response.data['metadata']['intencion'], 'recomendacion')
        self.assertEqual(
            mock_recomendar.call_args.kwargs['presupuesto_max_usd'],
            '1000',
        )

    def test_numero_pregunta_avanza_en_la_misma_sesion(self):
        self.client.force_authenticate(self.user)

        with patch('rag.services.chat.buscar_contexto', return_value=[]):
            primera = self.client.post(
                '/api/rag/consultar/',
                {'pregunta': 'Primera consulta'},
                format='json',
            )
            segunda = self.client.post(
                '/api/rag/consultar/',
                {
                    'pregunta': 'Segunda consulta',
                    'sesion_id': primera.data['sesion_id'],
                },
                format='json',
            )

        self.assertEqual(primera.data['numero_pregunta'], 1)
        self.assertEqual(segunda.data['numero_pregunta'], 2)
        self.assertFalse(segunda.data['sesion_reiniciada'])

    def test_sesion_se_reinicia_por_inactividad(self):
        self.client.force_authenticate(self.user)

        with patch('rag.services.chat.buscar_contexto', return_value=[]):
            primera = self.client.post(
                '/api/rag/consultar/',
                {'pregunta': 'Primera consulta'},
                format='json',
            )
            InteraccionPreventa.objects.filter(
                sesion_id=primera.data['sesion_id']
            ).update(fecha_hora=timezone.now() - timedelta(hours=2))
            segunda = self.client.post(
                '/api/rag/consultar/',
                {
                    'pregunta': 'Segunda consulta',
                    'sesion_id': primera.data['sesion_id'],
                },
                format='json',
            )

        self.assertNotEqual(primera.data['sesion_id'], segunda.data['sesion_id'])
        self.assertEqual(segunda.data['numero_pregunta'], 1)
        self.assertTrue(segunda.data['sesion_reiniciada'])
        self.assertEqual(segunda.data['motivo_reinicio'], 'inactividad')

    def test_reinicio_manual_crea_nueva_sesion(self):
        self.client.force_authenticate(self.user)

        with patch('rag.services.chat.buscar_contexto', return_value=[]):
            primera = self.client.post(
                '/api/rag/consultar/',
                {'pregunta': 'Primera consulta'},
                format='json',
            )
            segunda = self.client.post(
                '/api/rag/consultar/',
                {
                    'pregunta': 'Reiniciar conversación',
                    'sesion_id': primera.data['sesion_id'],
                    'reiniciar': True,
                },
                format='json',
            )

        self.assertNotEqual(primera.data['sesion_id'], segunda.data['sesion_id'])
        self.assertEqual(segunda.data['numero_pregunta'], 1)
        self.assertTrue(segunda.data['sesion_reiniciada'])
        self.assertEqual(segunda.data['motivo_reinicio'], 'manual')

    @override_settings(CHAT_SESSION_TIMEOUT_MINUTES=0)
    def test_timeout_desactivado_no_reinicia_sesion(self):
        self.client.force_authenticate(self.user)

        with patch('rag.services.chat.buscar_contexto', return_value=[]):
            primera = self.client.post(
                '/api/rag/consultar/',
                {'pregunta': 'Primera consulta'},
                format='json',
            )
            InteraccionPreventa.objects.filter(
                sesion_id=primera.data['sesion_id']
            ).update(fecha_hora=timezone.now() - timedelta(hours=2))
            segunda = self.client.post(
                '/api/rag/consultar/',
                {
                    'pregunta': 'Segunda consulta',
                    'sesion_id': primera.data['sesion_id'],
                },
                format='json',
            )

        self.assertEqual(primera.data['sesion_id'], segunda.data['sesion_id'])
        self.assertEqual(segunda.data['numero_pregunta'], 2)
        self.assertFalse(segunda.data['sesion_reiniciada'])

    def test_chat_consulta_catalogo_laptops(self):
        from catalogo.models import Categoria, Producto

        categoria = Categoria.objects.create(nombre='Laptops')
        Producto.objects.create(
            categoria=categoria,
            nombre_producto='Laptop Gamer X',
            precio_usd='999.00',
            stock_fisico=3,
            disponible=True,
            resumen='Laptop gaming 15 pulgadas',
            especificaciones={
                'tipo_equipo': 'laptop',
                'cpu': 'Ryzen 7',
                'gpu': 'RTX 4060',
                'ram': '16 GB',
                'almacenamiento': '1 TB SSD',
            },
        )
        self.client.force_authenticate(self.user)

        with patch('rag.services.chat.buscar_contexto', return_value=[]), patch(
            'rag.services.chat.generar_texto',
            return_value=(
                '- Laptop Gamer X: $999.00 USD\n'
                'Disponibilidad final sujeta a verificación con un asesor.'
            ),
        ) as mock_llm:
            response = self.client.post(
                '/api/rag/consultar/',
                {'pregunta': '¿Qué laptops disponibles tienen?'},
                format='json',
            )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('Laptop Gamer X', response.data['respuesta'])
        self.assertNotIn('3', response.data['respuesta'])
        self.assertEqual(response.data['guardrail'], '')
        self.assertFalse(response.data['escalado_whatsapp'])
        self.assertEqual(response.data['metadata']['intencion'], 'consulta_catalogo')
        prompt = mock_llm.call_args.kwargs['prompt']
        self.assertIn('Laptop Gamer X', prompt)
        self.assertIn('$999.00 USD', prompt)
        self.assertNotIn('stock_fisico', prompt)


class DocumentoRAGTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        crear_roles_por_defecto()
        cls.ventas = User.objects.create_user(
            username='ventas_rag',
            password='ClaveSegura123',
        )
        asignar_rol(cls.ventas, Rol.VENTAS)
        cls.admin = User.objects.create_user(
            username='admin_rag',
            password='ClaveSegura123',
        )
        asignar_rol(cls.admin, Rol.ADMINISTRADOR)
        cls.cliente = User.objects.create_user(
            username='cliente_rag',
            password='ClaveSegura123',
        )
        asignar_rol(cls.cliente, Rol.CLIENTE)

    def _documento(self):
        return DocumentoRAG.objects.create(
            titulo='Documento de prueba',
            tipo_doc=DocumentoRAG.TipoDocumento.FAQ,
            contenido_texto='Contenido de prueba',
            embedding_vector=_vector(),
        )

    def test_cliente_no_puede_gestionar_documentos(self):
        self.client.force_authenticate(self.cliente)
        response = self.client.get('/api/rag/documentos/')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_ventas_puede_listar_documentos(self):
        self._documento()
        self.client.force_authenticate(self.ventas)
        response = self.client.get('/api/rag/documentos/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['count'], 1)

    @patch('rag.views.crear_documentos')
    def test_ventas_puede_crear_documento(self, mock_crear):
        documento = self._documento()
        mock_crear.return_value = [documento]
        self.client.force_authenticate(self.ventas)

        response = self.client.post(
            '/api/rag/documentos/',
            {
                'titulo': 'Nuevo documento',
                'tipo_doc': 'FAQ',
                'contenido_texto': 'Contenido nuevo',
            },
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(len(response.data), 1)
        mock_crear.assert_called_once()

    def test_solo_admin_puede_eliminar_documento(self):
        documento = self._documento()
        self.client.force_authenticate(self.ventas)
        denegado = self.client.delete(
            f'/api/rag/documentos/{documento.id_documento}/'
        )
        self.assertEqual(denegado.status_code, status.HTTP_403_FORBIDDEN)

        self.client.force_authenticate(self.admin)
        eliminado = self.client.delete(
            f'/api/rag/documentos/{documento.id_documento}/'
        )
        self.assertEqual(eliminado.status_code, status.HTTP_204_NO_CONTENT)
