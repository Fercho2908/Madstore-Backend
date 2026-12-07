from django.urls import path
from rest_framework.routers import SimpleRouter
from rest_framework_simplejwt.views import TokenRefreshView

from .views import (
    CambioPasswordView,
    LoginView,
    LogoutView,
    PerfilView,
    RegistroClienteView,
    ReenviarVerificacionView,
    UsuarioInternoViewSet,
    VerificarEmailView,
)

router = SimpleRouter()
router.register('usuarios', UsuarioInternoViewSet, basename='usuario-interno')

urlpatterns = [
    path('register/', RegistroClienteView.as_view(), name='registro_cliente'),
    path('login/', LoginView.as_view(), name='login'),
    path('refresh/', TokenRefreshView.as_view(), name='token_refresh'),
    path('logout/', LogoutView.as_view(), name='logout'),
    path('me/', PerfilView.as_view(), name='perfil'),
    path('change-password/', CambioPasswordView.as_view(), name='cambio_password'),
    path('verify-email/', VerificarEmailView.as_view(), name='verificar_email'),
    path(
        'resend-verification/',
        ReenviarVerificacionView.as_view(),
        name='reenviar_verificacion',
    ),
    *router.urls,
]
