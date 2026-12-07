from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import override_settings
from rest_framework import status
from rest_framework.test import APITestCase

from usuarios.roles import Rol, asignar_rol, crear_roles_por_defecto

from .models import Categoria, Producto

User = get_user_model()


class CatalogoTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        crear_roles_por_defecto()
        cls.categoria = Categoria.objects.create(nombre='Procesadores')
        cls.producto = Producto.objects.create(
            categoria=cls.categoria,
            nombre_producto='CPU de prueba',
            precio_usd='100.00',
            stock_fisico=5,
            disponible=True,
            especificaciones={'tipo_componente': 'cpu', 'socket': 'AM4'},
        )

    def _usuario(self, username, rol):
        user = User.objects.create_user(
            username=username,
            password='ClaveSegura123',
        )
        asignar_rol(user, rol)
        return user

    def test_listado_publico_no_expone_stock(self):
        response = self.client.get('/api/catalogo/productos/')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        producto = response.data['results'][0]
        self.assertNotIn('stock_fisico', producto)
        self.assertNotIn('unidades_libres', producto)
        self.assertNotIn('unidades_reservadas', producto)
        self.assertIn('disponible', producto)
        self.assertIn('estado_disponibilidad', producto)

    def test_personal_interno_ve_stock(self):
        user = self._usuario('ventas', Rol.VENTAS)
        self.client.force_authenticate(user)

        response = self.client.get('/api/catalogo/productos/')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        producto = response.data['results'][0]
        self.assertEqual(producto['stock_fisico'], 5)
        self.assertIn('estado_disponibilidad', producto)
        self.assertIn('unidades_reservadas', producto)
        self.assertIn('unidades_libres', producto)

    def test_config_devuelve_reserva(self):
        response = self.client.get('/api/catalogo/config/')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response.data['reserva_horas'],
            settings.COTIZACION_RESERVA_VIDEZ_HORAS,
        )
        self.assertIsInstance(response.data['reserva_mensaje'], str)
        self.assertIn(
            str(settings.COTIZACION_RESERVA_VIDEZ_HORAS),
            response.data['reserva_mensaje'],
        )

    @override_settings(COTIZACION_RESERVA_VIDEZ_HORAS=12)
    def test_config_refleja_el_setting(self):
        response = self.client.get('/api/catalogo/config/')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['reserva_horas'], 12)
        self.assertIn('12', response.data['reserva_mensaje'])
        self.assertNotIn('24', response.data['reserva_mensaje'])

    def test_config_no_requiere_token(self):
        response = self.client.get('/api/catalogo/config/')

        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_cliente_no_puede_crear_producto(self):
        user = self._usuario('cliente', Rol.CLIENTE)
        self.client.force_authenticate(user)

        response = self.client.post(
            '/api/catalogo/productos/',
            {
                'nombre_producto': 'Producto no permitido',
                'categoria_id': self.categoria.id_categoria,
                'precio_usd': '10.00',
                'stock_fisico': 1,
                'especificaciones': {},
            },
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_ventas_puede_crear_producto(self):
        user = self._usuario('ventas2', Rol.VENTAS)
        self.client.force_authenticate(user)

        response = self.client.post(
            '/api/catalogo/productos/',
            {
                'nombre_producto': 'Producto nuevo',
                'categoria_id': self.categoria.id_categoria,
                'precio_usd': '10.00',
                'stock_fisico': 1,
                'especificaciones': {'tipo_componente': 'ram'},
            },
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data['stock_fisico'], 1)

    def test_stock_cero_marca_no_disponible(self):
        producto = Producto.objects.create(
            categoria=self.categoria,
            nombre_producto='Sin stock',
            precio_usd='10.00',
            stock_fisico=0,
            disponible=True,
        )
        producto.refresh_from_db()

        self.assertFalse(producto.disponible)

        producto.stock_fisico = 3
        producto.save()
        producto.refresh_from_db()
        self.assertTrue(producto.disponible)

    def test_no_elimina_categoria_con_productos(self):
        user = self._usuario('admin_catalogo', Rol.ADMINISTRADOR)
        self.client.force_authenticate(user)

        response = self.client.delete(
            f'/api/catalogo/categorias/{self.categoria.id_categoria}/'
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_filtros_invalidos_no_generan_error(self):
        response = self.client.get(
            '/api/catalogo/productos/?categoria=no-existe'
            '&disponible=quizas&destacado=quizas'
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['results'], [])

    def test_disponibilidad_es_publica(self):
        response = self.client.get(
            f'/api/catalogo/productos/{self.producto.id_producto}/disponibilidad/'
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data['disponible'])

    def test_filtros_precio_no_numericos_son_rechazados(self):
        response = self.client.get('/api/catalogo/productos/?precio_min=abc')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('precio_min', response.data)

        response = self.client.get('/api/catalogo/productos/?precio_max=10x')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('precio_max', response.data)
