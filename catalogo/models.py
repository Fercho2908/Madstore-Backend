from django.contrib.postgres.indexes import GinIndex
from django.core.validators import MinValueValidator
from django.db import models
from django.utils.text import slugify


class Categoria(models.Model):
    id_categoria = models.AutoField(primary_key=True)
    nombre = models.CharField(max_length=100)
    slug = models.SlugField(
        max_length=120,
        unique=True,
        blank=True,
        db_index=False,
    )
    descripcion = models.TextField(blank=True)
    orden = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = 'categoria'
        verbose_name = 'categoria'
        verbose_name_plural = 'categorias'
        ordering = ['orden', 'nombre']

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.nombre)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.nombre


class Producto(models.Model):
    id_producto = models.AutoField(primary_key=True)
    categoria = models.ForeignKey(
        Categoria,
        on_delete=models.PROTECT,
        db_column='id_categoria',
        related_name='productos',
    )
    nombre_producto = models.CharField(max_length=150)
    resumen = models.TextField(blank=True)
    imagen_url = models.URLField(blank=True)
    destacado = models.BooleanField(default=False)
    precio_usd = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(0)],
    )
    disponible = models.BooleanField(default=True)
    stock_fisico = models.IntegerField(
        default=0,
        validators=[MinValueValidator(0)],
    )
    especificaciones = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = 'producto'
        verbose_name = 'producto'
        verbose_name_plural = 'productos'
        ordering = ['nombre_producto']
        indexes = [
            GinIndex(
                name='producto_especificaciones_gin',
                fields=['especificaciones'],
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(precio_usd__gte=0),
                name='producto_precio_no_negativo',
            ),
            models.CheckConstraint(
                condition=models.Q(stock_fisico__gte=0),
                name='producto_stock_no_negativo',
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(disponible=False)
                    | models.Q(stock_fisico__gt=0)
                ),
                name='producto_disponible_requiere_stock',
            ),
        ]

    def save(self, *args, **kwargs):
        stock_anterior = None
        if not self._state.adding and self.pk:
            stock_anterior = (
                type(self).objects.filter(pk=self.pk)
                .values_list('stock_fisico', flat=True)
                .first()
            )

        if self.stock_fisico <= 0:
            self.disponible = False
        elif stock_anterior is not None and stock_anterior <= 0:
            self.disponible = True

        super().save(*args, **kwargs)

    def __str__(self):
        return self.nombre_producto
