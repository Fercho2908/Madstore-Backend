from urllib.parse import urlencode

from django.conf import settings
from django.contrib.auth import get_user_model
from django.shortcuts import redirect
from rest_framework import filters, generics, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView

from .models import PerfilUsuario
from .permissions import EsAdministrador
from .roles import Rol
from .serializers import (
    ActualizarPerfilSerializer,
    AdminPasswordResetSerializer,
    CambioPasswordSerializer,
    CustomTokenObtainPairSerializer,
    RegistroClienteSerializer,
    UsuarioInternoCreateSerializer,
    UsuarioInternoSerializer,
    UsuarioInternoUpdateSerializer,
    UsuarioSerializer,
)
from .services.email_verificacion import (
    VerificacionInvalida,
    enviar_verificacion,
    verificar_token,
)

User = get_user_model()


class RegistroClienteView(generics.CreateAPIView):
    permission_classes = [AllowAny]
    throttle_scope = 'auth'
    serializer_class = RegistroClienteSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        enviar_verificacion(user, request=request)

        return Response(
            {
                'usuario': UsuarioSerializer(user).data,
                'detail': (
                    'Te enviamos un correo para verificar tu cuenta. '
                    'Debes confirmarlo antes de iniciar sesión.'
                ),
            },
            status=status.HTTP_201_CREATED,
        )


class LoginView(TokenObtainPairView):
    permission_classes = [AllowAny]
    throttle_scope = 'auth'
    serializer_class = CustomTokenObtainPairSerializer


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        refresh_token = request.data.get('refresh')
        if not refresh_token:
            return Response(
                {'detail': 'Se requiere el token de refresco.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            token = RefreshToken(refresh_token)
            if str(token['user_id']) != str(request.user.pk):
                return Response(
                    {'detail': 'El token no pertenece al usuario autenticado.'},
                    status=status.HTTP_403_FORBIDDEN,
                )
            token.blacklist()
        except TokenError:
            return Response(
                {'detail': 'Token inválido o expirado.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(status=status.HTTP_204_NO_CONTENT)


class PerfilView(generics.RetrieveUpdateAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = UsuarioSerializer

    def get_object(self):
        return self.request.user

    def update(self, request, *args, **kwargs):
        serializer = ActualizarPerfilSerializer(
            self.get_object(),
            data=request.data,
            partial=kwargs.pop('partial', False),
            context={'request': request},
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(UsuarioSerializer(self.get_object()).data)


class CambioPasswordView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_scope = 'auth'

    def post(self, request):
        serializer = CambioPasswordSerializer(
            data=request.data,
            context={'request': request},
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response({'detail': 'Contraseña actualizada correctamente.'})


class VerificarEmailView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = 'auth'

    def get(self, request):
        token = request.query_params.get('token', '')
        try:
            verificar_token(token)
        except VerificacionInvalida as exc:
            destino = f"{settings.FRONTEND_URL}/login?" + urlencode(
                {'error': str(exc)}
            )
            return redirect(destino)

        destino = f"{settings.FRONTEND_URL}/login?" + urlencode(
            {'verificado': '1'}
        )
        return redirect(destino)

    def post(self, request):
        token = request.data.get('token', '')
        try:
            verificar_token(token)
        except VerificacionInvalida as exc:
            return Response(
                {'detail': str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response({'detail': 'Correo verificado correctamente.'})


class ReenviarVerificacionView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = 'auth'

    def post(self, request):
        email = (request.data.get('email') or '').strip().lower()
        user = None

        if request.user and request.user.is_authenticated:
            user = request.user
        elif email:
            user = User.objects.filter(
                email__iexact=email,
                is_active=True,
            ).first()

        if user is not None:
            perfil, _ = PerfilUsuario.objects.get_or_create(usuario=user)
            if not perfil.email_verificado:
                enviar_verificacion(user, request=request)

        return Response({
            'detail': (
                'Si el correo está registrado y sin verificar, '
                'te enviaremos un enlace de verificación.'
            )
        })


class UsuarioInternoViewSet(viewsets.ModelViewSet):
    permission_classes = [EsAdministrador]
    http_method_names = ['get', 'post', 'patch', 'put', 'head', 'options']
    serializer_class = UsuarioInternoSerializer
    filter_backends = (filters.SearchFilter, filters.OrderingFilter)
    search_fields = ('username', 'email', 'first_name', 'last_name')
    ordering_fields = ('date_joined', 'username', 'first_name', 'is_active')
    ordering = ('-date_joined',)

    def get_queryset(self):
        return (
            User.objects.filter(
                groups__name=Rol.VENTAS,
                is_superuser=False,
            )
            .select_related('perfil')
            .distinct()
        )

    def get_serializer_class(self):
        if self.action == 'create':
            return UsuarioInternoCreateSerializer
        if self.action in ('update', 'partial_update'):
            return UsuarioInternoUpdateSerializer
        return UsuarioInternoSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        enviar_verificacion(user, request=request)
        return Response(
            UsuarioInternoSerializer(user).data,
            status=status.HTTP_201_CREATED,
        )

    def _bloquear_autogestion(self, instance, request):
        if instance.pk == request.user.pk:
            raise PermissionDenied(
                'No puedes modificar tu propia cuenta desde esta sección.'
            )

    def update(self, request, *args, **kwargs):
        instance = self.get_object()
        self._bloquear_autogestion(instance, request)
        return super().update(request, *args, **kwargs)

    def partial_update(self, request, *args, **kwargs):
        instance = self.get_object()
        self._bloquear_autogestion(instance, request)
        return super().partial_update(request, *args, **kwargs)

    @action(detail=True, methods=['post'], url_path='reset-password')
    def reset_password(self, request, pk=None):
        usuario = self.get_object()
        serializer = AdminPasswordResetSerializer(
            data=request.data,
            context={'user': usuario, 'request': request},
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response({'detail': 'Contraseña actualizada correctamente.'})

    @action(detail=True, methods=['post'], url_path='resend-verificacion')
    def resend_verificacion(self, request, pk=None):
        usuario = self.get_object()
        perfil, _ = PerfilUsuario.objects.get_or_create(usuario=usuario)
        if not perfil.email_verificado:
            enviar_verificacion(usuario, request=request)
        return Response({'detail': 'Verificación reenviada si aplica.'})
