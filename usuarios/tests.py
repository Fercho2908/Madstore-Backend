from django.conf import settings
from django.contrib.admin.sites import AdminSite
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core import mail
from django.core.cache import cache
from django.test import override_settings
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from preventa.models import Cliente

from .admin import UserAdmin as UsuarioAdmin
from .models import PerfilUsuario
from .roles import Rol, asignar_rol, crear_roles_por_defecto
from .services.email_verificacion import (
    VerificacionInvalida,
    construir_token,
    verificar_token,
)

User = get_user_model()

LOCMEM_MAILERS = {
    'default': {
        'BACKEND': 'django.core.mail.backends.locmem.EmailBackend',
    },
}


def verificar_usuario(user):
    perfil, _ = PerfilUsuario.objects.get_or_create(usuario=user)
    perfil.email_verificado = True
    perfil.email_verificado_en = timezone.now()
    perfil.save(update_fields=['email_verificado', 'email_verificado_en'])
    return perfil


class RolesTests(APITestCase):
    def setUp(self):
        crear_roles_por_defecto()

    def test_grupos_creados_con_permisos(self):
        self.assertTrue(Group.objects.filter(name=Rol.CLIENTE).exists())
        self.assertTrue(Group.objects.filter(name=Rol.VENTAS).exists())
        self.assertTrue(Group.objects.filter(name=Rol.ADMINISTRADOR).exists())

        ventas = Group.objects.get(name=Rol.VENTAS)
        self.assertTrue(ventas.permissions.filter(codename='add_producto').exists())
        self.assertTrue(ventas.permissions.filter(codename='change_documentorag').exists())
        self.assertFalse(ventas.permissions.filter(codename='delete_producto').exists())
        self.assertFalse(ventas.permissions.filter(codename='add_user').exists())

    def test_asignar_rol_elimina_roles_previos(self):
        user = User.objects.create_user(username='vendedor', password='ClaveSegura123')
        asignar_rol(user, Rol.CLIENTE)
        asignar_rol(user, Rol.VENTAS)

        self.assertEqual(
            list(user.groups.values_list('name', flat=True)),
            [Rol.VENTAS],
        )
        self.assertTrue(user.is_staff)


@override_settings(MAILERS=LOCMEM_MAILERS)
class RegistroClienteTests(APITestCase):
    def setUp(self):
        cache.clear()
        crear_roles_por_defecto()
        mail.outbox.clear()
        self.payload = {
            'username': 'cliente1',
            'email': 'cliente1@example.com',
            'password': 'ClaveSegura123',
            'password2': 'ClaveSegura123',
            'nombre': 'Cliente Uno',
            'telefono': '04140000000',
        }

    def test_registro_crea_usuario_cliente_y_rol(self):
        response = self.client.post('/api/auth/register/', self.payload, format='json')

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertNotIn('access', response.data)
        self.assertNotIn('refresh', response.data)
        self.assertIn('detail', response.data)

        user = User.objects.get(username='cliente1')
        self.assertEqual(list(user.groups.values_list('name', flat=True)), [Rol.CLIENTE])
        self.assertFalse(user.is_staff)
        self.assertFalse(user.perfil.email_verificado)

        cliente = Cliente.objects.get(usuario=user)
        self.assertEqual(cliente.nombre, 'Cliente Uno')
        self.assertEqual(cliente.telefono, '04140000000')

        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['cliente1@example.com'])
        self.assertIn('Verifica tu correo', mail.outbox[0].subject)

    def test_registro_sin_tokens_y_login_bloqueado(self):
        self.client.post('/api/auth/register/', self.payload, format='json')

        login = self.client.post(
            '/api/auth/login/',
            {'username': 'cliente1', 'password': 'ClaveSegura123'},
            format='json',
        )

        self.assertEqual(login.status_code, status.HTTP_403_FORBIDDEN)
        self.assertIn('verificar', login.data['detail'].lower())

    def test_email_duplicado_es_rechazado(self):
        self.client.post('/api/auth/register/', self.payload, format='json')

        payload = {
            **self.payload,
            'username': 'cliente2',
            'email': 'CLIENTE1@example.com',
        }
        response = self.client.post('/api/auth/register/', payload, format='json')

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('email', response.data)

    def test_registro_rechaza_nombre_invalido(self):
        payload = {**self.payload, 'nombre': 'Cliente 123'}
        response = self.client.post('/api/auth/register/', payload, format='json')

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('nombre', response.data)

    def test_registro_rechaza_telefono_con_letras(self):
        payload = {**self.payload, 'telefono': '0414abc000'}
        response = self.client.post('/api/auth/register/', payload, format='json')

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('telefono', response.data)

    def test_registro_normaliza_telefono_y_acepta_acentos(self):
        payload = {
            **self.payload,
            'username': 'cliente3',
            'email': 'cliente3@example.com',
            'nombre': 'José Ñandú',
            'telefono': '+58 414-0000000',
        }
        response = self.client.post('/api/auth/register/', payload, format='json')

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        user = User.objects.get(username='cliente3')
        self.assertEqual(user.cliente.nombre, 'José Ñandú')
        self.assertEqual(user.cliente.telefono, '584140000000')

    def test_login_por_username_y_email(self):
        self.client.post('/api/auth/register/', self.payload, format='json')
        verificar_usuario(User.objects.get(username='cliente1'))

        por_username = self.client.post(
            '/api/auth/login/',
            {'username': 'cliente1', 'password': 'ClaveSegura123'},
            format='json',
        )
        por_email = self.client.post(
            '/api/auth/login/',
            {'username': 'cliente1@example.com', 'password': 'ClaveSegura123'},
            format='json',
        )

        self.assertEqual(por_username.status_code, status.HTTP_200_OK)
        self.assertEqual(por_email.status_code, status.HTTP_200_OK)
        self.assertEqual(por_email.data['usuario']['roles'], [Rol.CLIENTE.lower()])
        self.assertTrue(por_email.data['usuario']['email_verificado'])

    def test_logout_blacklistea_refresh(self):
        self.client.post('/api/auth/register/', self.payload, format='json')
        verificar_usuario(User.objects.get(username='cliente1'))

        login = self.client.post(
            '/api/auth/login/',
            {'username': 'cliente1', 'password': 'ClaveSegura123'},
            format='json',
        )
        access = login.data['access']
        refresh = login.data['refresh']

        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {access}')
        logout = self.client.post(
            '/api/auth/logout/',
            {'refresh': refresh},
            format='json',
        )
        self.client.credentials()
        renovacion = self.client.post(
            '/api/auth/refresh/',
            {'refresh': refresh},
            format='json',
        )

        self.assertEqual(logout.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(renovacion.status_code, status.HTTP_401_UNAUTHORIZED)


@override_settings(MAILERS=LOCMEM_MAILERS)
class PerfilTests(APITestCase):
    def setUp(self):
        cache.clear()
        crear_roles_por_defecto()
        mail.outbox.clear()
        self.user = User.objects.create_user(
            username='cliente1',
            email='cliente1@example.com',
            password='ClaveSegura123',
            first_name='Cliente Uno',
        )
        asignar_rol(self.user, Rol.CLIENTE)
        Cliente.objects.create(
            usuario=self.user,
            nombre='Cliente Uno',
            telefono='04140000000',
        )

    def test_perfil_requiere_autenticacion(self):
        response = self.client.get('/api/auth/me/')
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_perfil_devuelve_rol_y_cliente(self):
        self.client.force_authenticate(self.user)
        response = self.client.get('/api/auth/me/')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['roles'], [Rol.CLIENTE.lower()])
        self.assertEqual(response.data['cliente']['nombre'], 'Cliente Uno')
        self.assertFalse(response.data['email_verificado'])

    def test_perfil_devuelve_rol_interno_en_minusculas(self):
        admin = User.objects.create_user(
            username='admin1',
            email='admin1@example.com',
            password='ClaveSegura123',
        )
        asignar_rol(admin, Rol.ADMINISTRADOR)
        self.client.force_authenticate(admin)

        response = self.client.get('/api/auth/me/')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['roles'], [Rol.ADMINISTRADOR.lower()])

    def test_actualizar_perfil_sincroniza_cliente(self):
        self.client.force_authenticate(self.user)
        response = self.client.patch(
            '/api/auth/me/',
            {'first_name': 'Cliente Nuevo', 'telefono': '04240000000'},
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.user.cliente.refresh_from_db()
        self.assertEqual(self.user.cliente.nombre, 'Cliente Nuevo')
        self.assertEqual(self.user.cliente.telefono, '04240000000')

    def test_cambio_password(self):
        self.client.force_authenticate(self.user)
        response = self.client.post(
            '/api/auth/change-password/',
            {
                'old_password': 'ClaveSegura123',
                'new_password': 'NuevaClaveSegura123',
                'new_password2': 'NuevaClaveSegura123',
            },
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('NuevaClaveSegura123'))

    def test_cliente_no_accede_al_admin(self):
        self.client.force_login(self.user)
        response = self.client.get('/admin/')
        self.assertEqual(response.status_code, status.HTTP_302_FOUND)

    def test_actualizar_perfil_valida_nombre_y_telefono(self):
        self.client.force_authenticate(self.user)

        invalido = self.client.patch(
            '/api/auth/me/',
            {'first_name': 'Cliente9', 'telefono': '12-34ab'},
            format='json',
        )
        self.assertEqual(invalido.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('first_name', invalido.data)
        self.assertIn('telefono', invalido.data)

        valido = self.client.patch(
            '/api/auth/me/',
            {'first_name': 'María José', 'telefono': '+58 424-0000000'},
            format='json',
        )
        self.assertEqual(valido.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.user.cliente.refresh_from_db()
        self.assertEqual(self.user.first_name, 'María José')
        self.assertEqual(self.user.cliente.nombre, 'María José')
        self.assertEqual(self.user.cliente.telefono, '584240000000')

    def test_cambio_email_reinicia_verificacion_y_reenvia(self):
        verificar_usuario(self.user)
        self.client.force_authenticate(self.user)

        response = self.client.patch(
            '/api/auth/me/',
            {'email': 'nuevo@example.com'},
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        perfil = PerfilUsuario.objects.get(usuario=self.user)
        self.assertEqual(self.user.email, 'nuevo@example.com')
        self.assertFalse(perfil.email_verificado)
        self.assertIsNone(perfil.email_verificado_en)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['nuevo@example.com'])


@override_settings(MAILERS=LOCMEM_MAILERS)
class VerificacionEmailTests(APITestCase):
    def setUp(self):
        cache.clear()
        crear_roles_por_defecto()
        mail.outbox.clear()
        self.user = User.objects.create_user(
            username='cliente1',
            email='cliente1@example.com',
            password='ClaveSegura123',
        )

    def test_token_valido_marca_perfil_verificado(self):
        token = construir_token(self.user)

        user = verificar_token(token)

        self.assertEqual(user.pk, self.user.pk)
        perfil = PerfilUsuario.objects.get(usuario=self.user)
        self.assertTrue(perfil.email_verificado)
        self.assertIsNotNone(perfil.email_verificado_en)

    def test_token_alterado_es_rechazado(self):
        token = f'{construir_token(self.user)}alterado'

        with self.assertRaises(VerificacionInvalida):
            verificar_token(token)

    @override_settings(EMAIL_VERIFICATION_MAX_AGE_HOURS=-1)
    def test_token_expirado_es_rechazado(self):
        token = construir_token(self.user)

        with self.assertRaises(VerificacionInvalida):
            verificar_token(token)

    def test_token_invalido_si_cambia_el_email(self):
        token = construir_token(self.user)
        self.user.email = 'otro@example.com'
        self.user.save(update_fields=['email'])

        with self.assertRaises(VerificacionInvalida):
            verificar_token(token)

    def test_superusuario_se_crea_verificado(self):
        root = User.objects.create_superuser(
            username='root',
            email='root@example.com',
            password='ClaveSegura123',
        )

        self.assertTrue(root.perfil.email_verificado)

    def test_post_verificar_email(self):
        token = construir_token(self.user)

        response = self.client.post(
            '/api/auth/verify-email/',
            {'token': token},
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(
            PerfilUsuario.objects.get(usuario=self.user).email_verificado
        )

    def test_get_verificar_email_redirige_al_frontend(self):
        token = construir_token(self.user)

        response = self.client.get('/api/auth/verify-email/', {'token': token})

        self.assertEqual(response.status_code, status.HTTP_302_FOUND)
        self.assertTrue(response.url.startswith(f'{settings.FRONTEND_URL}/login?'))
        self.assertIn('verificado=1', response.url)

    def test_get_verificar_email_invalido_redirige_con_error(self):
        response = self.client.get(
            '/api/auth/verify-email/',
            {'token': 'invalido'},
        )

        self.assertEqual(response.status_code, status.HTTP_302_FOUND)
        self.assertIn('error=', response.url)

    def test_reenvio_respuesta_generica(self):
        desconocido = self.client.post(
            '/api/auth/resend-verification/',
            {'email': 'nadie@example.com'},
            format='json',
        )
        self.assertEqual(desconocido.status_code, status.HTTP_200_OK)
        self.assertEqual(len(mail.outbox), 0)

        conocido = self.client.post(
            '/api/auth/resend-verification/',
            {'email': self.user.email},
            format='json',
        )
        self.assertEqual(conocido.status_code, status.HTTP_200_OK)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.user.email])

        verificar_usuario(self.user)
        mail.outbox.clear()
        ya_verificado = self.client.post(
            '/api/auth/resend-verification/',
            {'email': self.user.email},
            format='json',
        )
        self.assertEqual(ya_verificado.status_code, status.HTTP_200_OK)
        self.assertEqual(len(mail.outbox), 0)

    def test_acciones_admin_marcan_y_desmarcan(self):
        admin = UsuarioAdmin(User, AdminSite())
        queryset = User.objects.filter(pk=self.user.pk)

        admin.marcar_email_verificado(None, queryset)
        self.assertTrue(
            PerfilUsuario.objects.get(usuario=self.user).email_verificado
        )

        admin.marcar_email_no_verificado(None, queryset)
        perfil = PerfilUsuario.objects.get(usuario=self.user)
        self.assertFalse(perfil.email_verificado)
        self.assertIsNone(perfil.email_verificado_en)


@override_settings(MAILERS=LOCMEM_MAILERS)
class UsuarioInternoManagementTests(APITestCase):
    def setUp(self):
        cache.clear()
        crear_roles_por_defecto()
        mail.outbox.clear()

        self.admin = User.objects.create_user(
            username='jefe',
            email='jefe@example.com',
            password='ClaveSegura123',
        )
        asignar_rol(self.admin, Rol.ADMINISTRADOR)

        self.ventas = User.objects.create_user(
            username='vendedor1',
            email='vendedor1@example.com',
            password='ClaveSegura123',
        )
        asignar_rol(self.ventas, Rol.VENTAS)

        self.cliente = User.objects.create_user(
            username='cliente9',
            email='cliente9@example.com',
            password='ClaveSegura123',
        )
        asignar_rol(self.cliente, Rol.CLIENTE)

        self.root = User.objects.create_superuser(
            username='root',
            email='root@example.com',
            password='ClaveSegura123',
        )

        self.nuevo_payload = {
            'username': 'vendedor2',
            'email': 'vendedor2@example.com',
            'first_name': 'Vendedor Dos',
            'password': 'ClaveSegura123',
            'rol': 'ventas',
        }

    def test_requiere_autenticacion(self):
        response = self.client.get('/api/auth/usuarios/')
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_no_ventas_no_cliente(self):
        for user in (self.ventas, self.cliente):
            self.client.force_authenticate(user)
            response = self.client.get('/api/auth/usuarios/')
            self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
            self.client.force_authenticate(None)

    def test_lista_solo_muestra_ventas(self):
        self.client.force_authenticate(self.admin)
        response = self.client.get('/api/auth/usuarios/')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        usernames = {item['username'] for item in response.data['results']}
        self.assertEqual(usernames, {'vendedor1'})

    def test_admin_crea_usuario_ventas(self):
        self.client.force_authenticate(self.admin)
        response = self.client.post(
            '/api/auth/usuarios/', self.nuevo_payload, format='json'
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data['rol'], Rol.VENTAS.lower())
        self.assertFalse(response.data['email_verificado'])
        self.assertNotIn('access', response.data)

        nuevo = User.objects.get(username='vendedor2')
        self.assertTrue(nuevo.is_staff)
        self.assertEqual(list(nuevo.groups.values_list('name', flat=True)), [Rol.VENTAS])
        self.assertFalse(nuevo.perfil.email_verificado)
        self.assertFalse(Cliente.objects.filter(usuario=nuevo).exists())

        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['vendedor2@example.com'])

    def test_no_puede_administrarse_otro_rol(self):
        self.client.force_authenticate(self.admin)
        response = self.client.post(
            '/api/auth/usuarios/',
            {**self.nuevo_payload, 'rol': 'administrador'},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('rol', response.data)

    def test_rechaza_duplicados(self):
        self.client.force_authenticate(self.admin)

        mismo_usuario = self.client.post(
            '/api/auth/usuarios/',
            {**self.nuevo_payload, 'username': 'VENDEDOR1'},
            format='json',
        )
        self.assertEqual(mismo_usuario.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('username', mismo_usuario.data)

        mismo_email = self.client.post(
            '/api/auth/usuarios/',
            {**self.nuevo_payload, 'email': 'VENDEDOR1@example.com'},
            format='json',
        )
        self.assertEqual(mismo_email.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('email', mismo_email.data)

    def test_rechaza_password_debil(self):
        self.client.force_authenticate(self.admin)
        response = self.client.post(
            '/api/auth/usuarios/',
            {**self.nuevo_payload, 'password': '12345678'},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('password', response.data)

    def test_desactivar_bloquea_login(self):
        verificar_usuario(self.ventas)

        self.client.force_authenticate(self.admin)
        response = self.client.patch(
            f'/api/auth/usuarios/{self.ventas.pk}/',
            {'is_active': False},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.client.force_authenticate(None)

        login = self.client.post(
            '/api/auth/login/',
            {'username': 'vendedor1', 'password': 'ClaveSegura123'},
            format='json',
        )
        self.assertEqual(login.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_cambio_email_reinicia_verificacion(self):
        verificar_usuario(self.ventas)
        mail.outbox.clear()

        self.client.force_authenticate(self.admin)
        response = self.client.patch(
            f'/api/auth/usuarios/{self.ventas.pk}/',
            {'email': 'vendedor1nuevo@example.com'},
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(
            PerfilUsuario.objects.get(usuario=self.ventas).email_verificado
        )
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['vendedor1nuevo@example.com'])

    def test_reset_password_por_admin(self):
        self.client.force_authenticate(self.admin)
        response = self.client.post(
            f'/api/auth/usuarios/{self.ventas.pk}/reset-password/',
            {'password': 'NuevaClaveSegura123'},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.ventas.refresh_from_db()
        self.assertTrue(self.ventas.check_password('NuevaClaveSegura123'))

    def test_reset_password_rechaza_debil(self):
        self.client.force_authenticate(self.admin)
        response = self.client.post(
            f'/api/auth/usuarios/{self.ventas.pk}/reset-password/',
            {'password': '12345678'},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('password', response.data)

    def test_no_alcanza_superuser_ni_admin(self):
        self.client.force_authenticate(self.admin)
        for objetivo in (self.root, self.admin):
            response = self.client.patch(
                f'/api/auth/usuarios/{objetivo.pk}/',
                {'is_active': False},
                format='json',
            )
            self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_delete_no_permitido(self):
        self.client.force_authenticate(self.admin)
        response = self.client.delete(f'/api/auth/usuarios/{self.ventas.pk}/')
        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)
