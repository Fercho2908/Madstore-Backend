import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models

from .validators import validar_nombre_persona, validar_telefono


class Cliente(models.Model):
    id_cliente = models.AutoField(primary_key=True)
    usuario = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='cliente',
        db_column='id_usuario',
    )
    nombre = models.CharField(max_length=16)
    telefono = models.CharField(max_length=20, blank=True)
    fecha_registro = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'cliente'
        verbose_name = 'cliente'
        verbose_name_plural = 'clientes'
        ordering = ['-fecha_registro']

    def clean(self):
        super().clean()
        errores = {}
        nombre = (self.nombre or '').strip()
        if not nombre:
            errores['nombre'] = 'El nombre es obligatorio.'
        else:
            try:
                self.nombre = validar_nombre_persona(nombre)
            except ValidationError as exc:
                errores['nombre'] = exc.messages

        try:
            self.telefono = validar_telefono(self.telefono)
        except ValidationError as exc:
            errores['telefono'] = exc.messages

        if errores:
            raise ValidationError(errores)

    def save(self, *args, **kwargs):
        self.nombre = validar_nombre_persona((self.nombre or '').strip())
        self.telefono = validar_telefono(self.telefono)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.nombre


class InteraccionPreventa(models.Model):
    id_interaccion = models.AutoField(primary_key=True)
    cliente = models.ForeignKey(
        Cliente,
        on_delete=models.CASCADE,
        db_column='id_cliente',
        related_name='interacciones',
    )
    pregunta_usuario = models.TextField()
    respuesta_ia = models.TextField()
    fecha_hora = models.DateTimeField(auto_now_add=True)
    sesion_id = models.UUIDField(
        default=uuid.uuid4,
        editable=False,
        db_index=True,
    )
    numero_pregunta = models.PositiveIntegerField(default=1)
    escalado_whatsapp = models.BooleanField(default=False)
    guardrail = models.CharField(max_length=50, blank=True)
    fuentes = models.JSONField(default=list, blank=True)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = 'interaccion_preventa'
        verbose_name = 'interacción de preventa'
        verbose_name_plural = 'interacciones de preventa'
        ordering = ['-fecha_hora']
        indexes = [
            models.Index(
                fields=['cliente', 'fecha_hora'],
                name='interaccion_cliente_fecha_idx',
            ),
            models.Index(
                fields=['cliente', 'sesion_id', 'numero_pregunta'],
                name='interaccion_sesion_idx',
            ),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=['cliente', 'sesion_id', 'numero_pregunta'],
                name='interaccion_sesion_numero_unico',
            ),
        ]

    def __str__(self):
        return f'Interacción {self.id_interaccion} - {self.cliente.nombre}'


class Cotizacion(models.Model):
    class UsoPretendido(models.TextChoices):
        GAMING = 'Gaming', 'Gaming'
        DISENO_GRAFICO_EDICION = (
            'Diseño gráfico / Edición',
            'Diseño gráfico / Edición',
        )
        OFICINA = 'Oficina', 'Oficina'
        STREAMING = 'Streaming', 'Streaming'
        ESTUDIOS = 'Estudios', 'Estudios'
        HOGAR = 'Hogar', 'Hogar'
        DESARROLLO_SOFTWARE = (
            'Desarrollo de software',
            'Desarrollo de software',
        )
        OTROS = 'Otros', 'Otros'

    class Estado(models.TextChoices):
        ENVIADO = 'Enviado', 'Enviado'
        COMPRA_FINALIZADA = 'Compra finalizada', 'Compra finalizada'
        DEVOLUCION = 'Devolución', 'Devolución'
        CANCELADA = 'Cancelada', 'Cancelada'

    class OrigenRecomendacion(models.TextChoices):
        MANUAL = 'MANUAL', 'Manual'
        IA = 'IA', 'IA'
        DETERMINISTA_FALLBACK = (
            'DETERMINISTA_FALLBACK',
            'Determinista (fallback)',
        )

    id_cotizacion = models.AutoField(primary_key=True)
    interaccion = models.OneToOneField(
        InteraccionPreventa,
        on_delete=models.CASCADE,
        db_column='id_interaccion',
        related_name='cotizacion',
    )
    cliente = models.ForeignKey(
        Cliente,
        on_delete=models.PROTECT,
        db_column='id_cliente',
        related_name='cotizaciones',
    )
    monto_total_usd = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(0)],
    )
    uso_pretendido = models.CharField(
        max_length=50,
        choices=UsoPretendido.choices,
    )
    estado = models.CharField(
        max_length=30,
        choices=Estado.choices,
        default=Estado.ENVIADO,
    )
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    presupuesto_max_usd = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0)],
    )
    notas = models.TextField(blank=True)
    origen_recomendacion = models.CharField(
        max_length=30,
        choices=OrigenRecomendacion.choices,
        default=OrigenRecomendacion.MANUAL,
    )
    modelo_ia = models.CharField(max_length=100, blank=True)
    prompt_version = models.CharField(max_length=50, blank=True)
    intentos_ia = models.PositiveIntegerField(default=0)
    recomendacion_metadata = models.JSONField(default=dict, blank=True)
    stock_descontado = models.BooleanField(default=False)
    fecha_conversion = models.DateTimeField(null=True, blank=True)
    convertida_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='cotizaciones_convertidas',
        db_column='id_usuario_conversion',
    )
    fecha_reversion = models.DateTimeField(null=True, blank=True)
    revertida_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='cotizaciones_revertidas',
        db_column='id_usuario_reversion',
    )
    motivo_reversion = models.TextField(blank=True)

    class Meta:
        db_table = 'cotizacion'
        verbose_name = 'cotización'
        verbose_name_plural = 'cotizaciones'
        ordering = ['-fecha_creacion']
        indexes = [
            models.Index(fields=['estado'], name='cotizacion_estado_idx'),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(monto_total_usd__gte=0),
                name='cotizacion_monto_no_negativo',
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(presupuesto_max_usd__isnull=True)
                    | models.Q(presupuesto_max_usd__gte=0)
                ),
                name='cotizacion_presupuesto_no_negativo',
            ),
        ]

    def clean(self):
        super().clean()
        if (
            self.interaccion_id
            and self.cliente_id
            and self.interaccion.cliente_id != self.cliente_id
        ):
            raise ValidationError({
                'cliente': 'El cliente debe coincidir con el cliente de la interacción.',
            })

    def __str__(self):
        return f'Cotización {self.id_cotizacion} - {self.cliente.nombre}'


class DetalleCotizacion(models.Model):
    id_detalle = models.AutoField(primary_key=True)
    cotizacion = models.ForeignKey(
        Cotizacion,
        on_delete=models.CASCADE,
        db_column='id_cotizacion',
        related_name='detalles',
    )
    producto = models.ForeignKey(
        'catalogo.Producto',
        on_delete=models.PROTECT,
        db_column='id_producto',
        related_name='detalles_cotizacion',
    )
    cantidad = models.IntegerField(validators=[MinValueValidator(1)])
    precio_unitario_usd = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(0)],
    )

    class Meta:
        db_table = 'detalle_cotizacion'
        verbose_name = 'detalle de cotización'
        verbose_name_plural = 'detalles de cotización'
        ordering = ['id_detalle']
        constraints = [
            models.CheckConstraint(
                condition=models.Q(cantidad__gte=1),
                name='detalle_cantidad_positiva',
            ),
            models.CheckConstraint(
                condition=models.Q(precio_unitario_usd__gte=0),
                name='detalle_precio_no_negativo',
            ),
            models.UniqueConstraint(
                fields=['cotizacion', 'producto'],
                name='detalle_cotizacion_unico',
            ),
        ]

    def __str__(self):
        return f'Detalle {self.id_detalle} - {self.producto.nombre_producto}'


class ClickWhatsApp(models.Model):
    class Origen(models.TextChoices):
        CHAT = 'chat', 'Chat'
        COTIZACION = 'cotizacion', 'Cotización'
        CUENTA = 'cuenta', 'Cuenta'
        PANEL = 'panel', 'Panel'
        DESCONOCIDO = 'desconocido', 'Desconocido'

    id_click = models.AutoField(primary_key=True)
    creado_en = models.DateTimeField(auto_now_add=True)
    origen = models.CharField(
        max_length=20,
        choices=Origen.choices,
        default=Origen.DESCONOCIDO,
    )
    interaccion = models.ForeignKey(
        InteraccionPreventa,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='clicks_whatsapp',
    )
    cotizacion = models.ForeignKey(
        Cotizacion,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='clicks_whatsapp',
    )
    cliente = models.ForeignKey(
        Cliente,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='clicks_whatsapp',
    )
    sesion_id = models.UUIDField(null=True, blank=True, db_index=True)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = 'click_whatsapp'
        verbose_name = 'clic de WhatsApp'
        verbose_name_plural = 'clics de WhatsApp'
        ordering = ['-creado_en']
        indexes = [
            models.Index(fields=['creado_en'], name='click_whatsapp_fecha_idx'),
            models.Index(
                fields=['origen', 'creado_en'],
                name='click_wa_origen_fecha_idx',
            ),
        ]

    def __str__(self):
        return f'Clic WhatsApp {self.id_click} ({self.origen})'


class ConsultaProducto(models.Model):
    class TipoEvento(models.TextChoices):
        CATALOGO_CONTEXTO = 'catalogo_contexto', 'Contexto de catálogo'
        RECOMENDACION = 'recomendacion_seleccion', 'Selección recomendada'
        COTIZACION = 'cotizacion', 'Cotización'

    id_consulta_producto = models.AutoField(primary_key=True)
    creado_en = models.DateTimeField(auto_now_add=True)
    interaccion = models.ForeignKey(
        InteraccionPreventa,
        on_delete=models.CASCADE,
        related_name='consultas_producto',
    )
    producto = models.ForeignKey(
        'catalogo.Producto',
        on_delete=models.CASCADE,
        related_name='consultas_producto',
    )
    tipo_evento = models.CharField(max_length=30, choices=TipoEvento.choices)

    class Meta:
        db_table = 'consulta_producto'
        verbose_name = 'consulta de producto'
        verbose_name_plural = 'consultas de producto'
        ordering = ['-creado_en']
        indexes = [
            models.Index(
                fields=['producto', 'creado_en'],
                name='cons_prod_fecha_idx',
            ),
            models.Index(
                fields=['tipo_evento', 'creado_en'],
                name='cons_prod_tipo_fecha_idx',
            ),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=['interaccion', 'producto', 'tipo_evento'],
                name='consulta_producto_unica',
            ),
        ]

    def __str__(self):
        return f'Consulta producto {self.producto_id} ({self.tipo_evento})'


class DemandaInsatisfecha(models.Model):
    class Tipo(models.TextChoices):
        AGOTADO = 'agotado', 'Producto agotado/no disponible'
        SIN_COINCIDENCIA = 'sin_coincidencia', 'Sin producto coincidente'

    id_demanda = models.AutoField(primary_key=True)
    creado_en = models.DateTimeField(auto_now_add=True)
    interaccion = models.ForeignKey(
        InteraccionPreventa,
        on_delete=models.CASCADE,
        related_name='demandas_insatisfechas',
    )
    cliente = models.ForeignKey(
        Cliente,
        on_delete=models.CASCADE,
        related_name='demandas_insatisfechas',
    )
    sesion_id = models.UUIDField(db_index=True)
    termino_busqueda = models.CharField(max_length=200, blank=True)
    categoria_detectada = models.CharField(max_length=120, blank=True)
    producto = models.ForeignKey(
        'catalogo.Producto',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='demandas_insatisfechas',
    )
    tipo = models.CharField(max_length=20, choices=Tipo.choices)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = 'demanda_insatisfecha'
        verbose_name = 'demanda insatisfecha'
        verbose_name_plural = 'demandas insatisfechas'
        ordering = ['-creado_en']
        indexes = [
            models.Index(
                fields=['tipo', 'creado_en'],
                name='demanda_tipo_fecha_idx',
            ),
            models.Index(
                fields=['producto', 'creado_en'],
                name='demanda_producto_fecha_idx',
            ),
        ]

    def __str__(self):
        return f'Demanda {self.tipo} ({self.termino_busqueda[:30]})'


class SesionChatResumen(models.Model):
    id_resumen = models.AutoField(primary_key=True)
    cliente = models.ForeignKey(
        Cliente,
        on_delete=models.CASCADE,
        related_name='resumenes_sesion_chat',
    )
    sesion_id = models.UUIDField()
    inicio_en = models.DateTimeField()
    ultimo_evento_en = models.DateTimeField()
    total_preguntas = models.PositiveIntegerField(default=0)
    ultima_pregunta = models.PositiveIntegerField(default=0)
    ultima_intencion = models.CharField(max_length=50, blank=True)
    ultimo_guardrail = models.CharField(max_length=50, blank=True)
    escalada = models.BooleanField(default=False)
    tuvo_cotizacion = models.BooleanField(default=False)
    uso_pretendido = models.CharField(max_length=50, blank=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'sesion_chat_resumen'
        verbose_name = 'resumen de sesión de chat'
        verbose_name_plural = 'resúmenes de sesión de chat'
        ordering = ['-ultimo_evento_en']
        constraints = [
            models.UniqueConstraint(
                fields=['cliente', 'sesion_id'],
                name='sesion_chat_resumen_unica',
            ),
        ]
        indexes = [
            models.Index(
                fields=['ultimo_evento_en'],
                name='sesion_chat_ultimo_evento_idx',
            ),
            models.Index(
                fields=['escalada', 'tuvo_cotizacion'],
                name='sesion_chat_estado_idx',
            ),
        ]

    def __str__(self):
        return f'Sesión {self.sesion_id} ({self.cliente_id})'
