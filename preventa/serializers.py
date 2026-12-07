from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from catalogo.services.disponibilidad import reserva_activa_hasta

from .models import (
    Cliente,
    Cotizacion,
    DetalleCotizacion,
    InteraccionPreventa,
)
from .services.whatsapp import whatsapp_url
from .validators import validar_nombre_persona, validar_telefono


class ClienteSerializer(serializers.ModelSerializer):
    usuario_id = serializers.IntegerField(read_only=True)

    class Meta:
        model = Cliente
        fields = (
            'id_cliente',
            'usuario_id',
            'nombre',
            'telefono',
            'fecha_registro',
        )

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


class InteraccionPreventaSerializer(serializers.ModelSerializer):
    class Meta:
        model = InteraccionPreventa
        fields = (
            'id_interaccion',
            'cliente',
            'sesion_id',
            'numero_pregunta',
            'pregunta_usuario',
            'respuesta_ia',
            'escalado_whatsapp',
            'guardrail',
            'fuentes',
            'metadata',
            'fecha_hora',
        )
        read_only_fields = fields


class DetalleCotizacionSerializer(serializers.ModelSerializer):
    producto_id = serializers.IntegerField(source='producto.id_producto', read_only=True)
    nombre_producto = serializers.CharField(
        source='producto.nombre_producto',
        read_only=True,
    )

    class Meta:
        model = DetalleCotizacion
        fields = (
            'id_detalle',
            'producto_id',
            'nombre_producto',
            'cantidad',
            'precio_unitario_usd',
        )


class CotizacionSerializer(serializers.ModelSerializer):
    detalles = DetalleCotizacionSerializer(many=True, read_only=True)
    cliente_nombre = serializers.CharField(
        source='cliente.nombre',
        read_only=True,
    )
    whatsapp_url = serializers.SerializerMethodField()
    reserva_expira_en = serializers.SerializerMethodField()

    class Meta:
        model = Cotizacion
        fields = (
            'id_cotizacion',
            'interaccion',
            'cliente',
            'cliente_nombre',
            'monto_total_usd',
            'uso_pretendido',
            'estado',
            'fecha_creacion',
            'reserva_expira_en',
            'presupuesto_max_usd',
            'notas',
            'origen_recomendacion',
            'modelo_ia',
            'prompt_version',
            'intentos_ia',
            'recomendacion_metadata',
            'stock_descontado',
            'fecha_conversion',
            'convertida_por',
            'fecha_reversion',
            'revertida_por',
            'motivo_reversion',
            'detalles',
            'whatsapp_url',
        )
        read_only_fields = fields

    def get_whatsapp_url(self, obj):
        return whatsapp_url(obj)

    def get_reserva_expira_en(self, obj):
        return reserva_activa_hasta(obj)


class ItemCotizacionSerializer(serializers.Serializer):
    producto_id = serializers.IntegerField(min_value=1)
    cantidad = serializers.IntegerField(min_value=1, default=1)


class CotizacionCreateSerializer(serializers.Serializer):
    cliente_id = serializers.IntegerField(
        required=False,
        write_only=True,
        min_value=1,
    )
    interaccion = serializers.IntegerField(required=False, min_value=1)
    uso_pretendido = serializers.ChoiceField(
        choices=Cotizacion.UsoPretendido.choices,
    )
    items = ItemCotizacionSerializer(many=True)
    presupuesto_max_usd = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        min_value=0,
        required=False,
        allow_null=True,
    )
    notas = serializers.CharField(required=False, allow_blank=True, default='')

    def validate_items(self, value):
        if not value:
            raise serializers.ValidationError(
                'La cotización debe incluir al menos un producto.'
            )
        ids = [item['producto_id'] for item in value]
        if len(ids) != len(set(ids)):
            raise serializers.ValidationError(
                'No se puede repetir el mismo producto.'
            )
        return value


class MotivoReversionSerializer(serializers.Serializer):
    motivo_reversion = serializers.CharField()


class CompatibilidadRequestSerializer(serializers.Serializer):
    productos = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        allow_empty=False,
    )


class RecomendacionRequestSerializer(serializers.Serializer):
    cliente_id = serializers.IntegerField(
        required=False,
        write_only=True,
        min_value=1,
    )
    uso_pretendido = serializers.ChoiceField(
        choices=Cotizacion.UsoPretendido.choices,
    )
    presupuesto_max_usd = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        min_value=0,
        required=True,
        allow_null=False,
    )
    preferencias = serializers.JSONField(required=False, default=dict)
    notas = serializers.CharField(required=False, allow_blank=True, default='')
    tipo_equipo = serializers.ChoiceField(
        choices=('auto', 'laptop', 'escritorio', 'componentes'),
        required=False,
        default='auto',
    )
    guardar_cotizacion = serializers.BooleanField(default=False)
