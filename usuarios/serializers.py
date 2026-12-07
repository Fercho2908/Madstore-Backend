from django.contrib.auth import get_user_model, password_validation
from django.core.exceptions import ObjectDoesNotExist
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from preventa.models import Cliente
from preventa.validators import validar_nombre_persona, validar_telefono

from .roles import Rol, asignar_rol, rol_de
from .services.email_verificacion import (
    enviar_verificacion,
    esta_verificado,
    reiniciar_verificacion,
)

User = get_user_model()


class RegistroClienteSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=16)
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True)
    password2 = serializers.CharField(write_only=True)
    nombre = serializers.CharField(max_length=16)
    telefono = serializers.CharField(max_length=20, required=False, allow_blank=True)

    def validate_username(self, value):
        value = value.strip()
        if any(ch.isspace() for ch in value):
            raise serializers.ValidationError(
                'El usuario no puede contener espacios.'
            )
        if len(value) > 16:
            raise serializers.ValidationError(
                'Este campo debe tener como máximo 16 caracteres.'
            )
        if User.objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError('Este nombre de usuario ya está en uso.')
        return value

    def validate_email(self, value):
        value = value.lower()
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError('Este correo ya está registrado.')
        return value

    def validate_nombre(self, value):
        try:
            return validar_nombre_persona(value, max_length=16)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages) from exc

    def validate_telefono(self, value):
        try:
            return validar_telefono(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages) from exc

    def validate(self, attrs):
        if attrs['password'] != attrs['password2']:
            raise serializers.ValidationError({
                'password2': 'Las contraseñas no coinciden.',
            })

        usuario_temporal = User(
            username=attrs.get('username'),
            email=attrs.get('email'),
        )
        try:
            password_validation.validate_password(
                attrs['password'],
                user=usuario_temporal,
            )
        except DjangoValidationError as exc:
            raise serializers.ValidationError({
                'password': list(exc.messages),
            }) from exc

        return attrs

    @transaction.atomic
    def create(self, validated_data):
        user = User.objects.create_user(
            username=validated_data['username'],
            email=validated_data['email'],
            password=validated_data['password'],
            first_name=validated_data['nombre'],
        )
        asignar_rol(user, Rol.CLIENTE)
        Cliente.objects.create(
            usuario=user,
            nombre=validated_data['nombre'],
            telefono=validated_data.get('telefono', ''),
        )
        return user


class UsuarioSerializer(serializers.ModelSerializer):
    roles = serializers.SerializerMethodField()
    cliente = serializers.SerializerMethodField()
    email_verificado = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = (
            'id',
            'username',
            'email',
            'first_name',
            'last_name',
            'is_staff',
            'is_active',
            'email_verificado',
            'roles',
            'cliente',
            'date_joined',
        )
        read_only_fields = fields

    def get_roles(self, obj):
        rol = rol_de(obj)
        return [rol.lower()] if rol else []

    def get_email_verificado(self, obj):
        return esta_verificado(obj)

    def get_cliente(self, obj):
        try:
            cliente = obj.cliente
        except ObjectDoesNotExist:
            return None

        return {
            'id_cliente': cliente.id_cliente,
            'nombre': cliente.nombre,
            'telefono': cliente.telefono,
        }


class ActualizarPerfilSerializer(serializers.Serializer):
    email = serializers.EmailField(required=False)
    first_name = serializers.CharField(max_length=16, required=False, allow_blank=True)
    last_name = serializers.CharField(max_length=16, required=False, allow_blank=True)
    telefono = serializers.CharField(max_length=20, required=False, allow_blank=True)

    def validate_email(self, value):
        value = value.lower()
        if User.objects.filter(email__iexact=value).exclude(
            pk=self.instance.pk,
        ).exists():
            raise serializers.ValidationError('Este correo ya está registrado.')
        return value

    def validate_first_name(self, value):
        if not value:
            return value
        try:
            return validar_nombre_persona(value, max_length=16)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages) from exc

    def validate_last_name(self, value):
        if not value:
            return value
        try:
            return validar_nombre_persona(value, max_length=16)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages) from exc

    def validate_telefono(self, value):
        try:
            return validar_telefono(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages) from exc

    @transaction.atomic
    def update(self, instance, validated_data):
        telefono = validated_data.pop('telefono', None)
        email_anterior = instance.email or ''
        email_nuevo = validated_data.get('email')
        email_cambio = (
            email_nuevo is not None
            and email_nuevo.lower() != email_anterior.lower()
        )

        for campo, valor in validated_data.items():
            setattr(instance, campo, valor)
        instance.save()

        try:
            cliente = instance.cliente
        except ObjectDoesNotExist:
            cliente = None

        if cliente is not None:
            campos_cliente = []
            if telefono is not None:
                cliente.telefono = telefono
                campos_cliente.append('telefono')
            if instance.first_name:
                cliente.nombre = instance.first_name
                campos_cliente.append('nombre')
            if campos_cliente:
                cliente.save(update_fields=campos_cliente)

        if email_cambio:
            reiniciar_verificacion(instance)
            enviar_verificacion(
                instance,
                request=self.context.get('request'),
            )

        return instance


class CambioPasswordSerializer(serializers.Serializer):
    old_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True)
    new_password2 = serializers.CharField(write_only=True)

    def validate_old_password(self, value):
        if not self.context['request'].user.check_password(value):
            raise serializers.ValidationError('La contraseña actual no es correcta.')
        return value

    def validate(self, attrs):
        if attrs['new_password'] != attrs['new_password2']:
            raise serializers.ValidationError({
                'new_password2': 'Las contraseñas no coinciden.',
            })

        try:
            password_validation.validate_password(
                attrs['new_password'],
                user=self.context['request'].user,
            )
        except DjangoValidationError as exc:
            raise serializers.ValidationError({
                'new_password': list(exc.messages),
            }) from exc

        return attrs

    def save(self, **kwargs):
        user = self.context['request'].user
        user.set_password(self.validated_data['new_password'])
        user.save(update_fields=['password'])
        return user


class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        rol = rol_de(user)
        token['rol'] = rol.lower() if rol else None
        try:
            token['cliente_id'] = user.cliente.id_cliente
        except ObjectDoesNotExist:
            token['cliente_id'] = None
        return token

    def validate(self, attrs):
        identificador = attrs.get(self.username_field)
        if identificador and '@' in identificador:
            user = User.objects.filter(email__iexact=identificador).first()
            if user:
                attrs[self.username_field] = user.get_username()

        data = super().validate(attrs)
        if not esta_verificado(self.user):
            raise PermissionDenied(
                'Debes verificar tu correo electrónico antes de iniciar sesión.'
            )
        data['usuario'] = UsuarioSerializer(self.user).data
        return data


class UsuarioInternoSerializer(serializers.ModelSerializer):
    rol = serializers.SerializerMethodField()
    email_verificado = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = (
            'id',
            'username',
            'email',
            'first_name',
            'last_name',
            'is_active',
            'email_verificado',
            'rol',
            'date_joined',
            'last_login',
        )
        read_only_fields = fields

    def get_rol(self, obj):
        rol = rol_de(obj)
        return rol.lower() if rol else None

    def get_email_verificado(self, obj):
        return esta_verificado(obj)


class UsuarioInternoCreateSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=16)
    email = serializers.EmailField()
    first_name = serializers.CharField(max_length=16)
    last_name = serializers.CharField(
        max_length=16,
        required=False,
        allow_blank=True,
    )
    password = serializers.CharField(write_only=True)
    rol = serializers.ChoiceField(choices=('ventas',), default='ventas')

    def validate_username(self, value):
        value = value.strip()
        if any(ch.isspace() for ch in value):
            raise serializers.ValidationError(
                'El usuario no puede contener espacios.'
            )
        if len(value) > 16:
            raise serializers.ValidationError(
                'Este campo debe tener como máximo 16 caracteres.'
            )
        if User.objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError('Este nombre de usuario ya está en uso.')
        return value

    def validate_email(self, value):
        value = value.lower()
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError('Este correo ya está registrado.')
        return value

    def validate_first_name(self, value):
        try:
            return validar_nombre_persona(value, max_length=16)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages) from exc

    def validate_last_name(self, value):
        if not value:
            return value
        try:
            return validar_nombre_persona(value, max_length=16)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages) from exc

    def validate_password(self, value):
        usuario_temporal = User(username=self.initial_data.get('username'))
        try:
            password_validation.validate_password(value, user=usuario_temporal)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(list(exc.messages)) from exc
        return value

    @transaction.atomic
    def create(self, validated_data):
        user = User.objects.create_user(
            username=validated_data['username'],
            email=validated_data['email'],
            password=validated_data['password'],
            first_name=validated_data['first_name'],
            last_name=validated_data.get('last_name', ''),
        )
        asignar_rol(user, Rol.VENTAS)
        return user


class UsuarioInternoUpdateSerializer(serializers.ModelSerializer):
    first_name = serializers.CharField(max_length=16, required=False)
    last_name = serializers.CharField(
        max_length=16,
        required=False,
        allow_blank=True,
    )

    class Meta:
        model = User
        fields = ('email', 'first_name', 'last_name', 'is_active')

    def validate_email(self, value):
        value = value.lower()
        if User.objects.filter(email__iexact=value).exclude(
            pk=self.instance.pk,
        ).exists():
            raise serializers.ValidationError('Este correo ya está registrado.')
        return value

    def validate_first_name(self, value):
        if not value:
            return value
        try:
            return validar_nombre_persona(value, max_length=16)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages) from exc

    def validate_last_name(self, value):
        if not value:
            return value
        try:
            return validar_nombre_persona(value, max_length=16)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages) from exc

    @transaction.atomic
    def update(self, instance, validated_data):
        email_anterior = instance.email or ''
        email_nuevo = validated_data.get('email')
        email_cambio = (
            email_nuevo is not None
            and email_nuevo.lower() != email_anterior.lower()
        )

        for campo, valor in validated_data.items():
            setattr(instance, campo, valor)
        instance.save()

        if email_cambio:
            reiniciar_verificacion(instance)
            enviar_verificacion(instance, request=self.context.get('request'))

        return instance


class AdminPasswordResetSerializer(serializers.Serializer):
    password = serializers.CharField(write_only=True)

    def validate_password(self, value):
        usuario = self.context.get('user')
        try:
            password_validation.validate_password(value, user=usuario)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(list(exc.messages)) from exc
        return value

    def save(self, **kwargs):
        usuario = self.context['user']
        usuario.set_password(self.validated_data['password'])
        usuario.save(update_fields=['password'])
        return usuario
