from rest_framework import serializers

from .models import Categoria, Producto
from .services.disponibilidad import CONSULTAR, DISPONIBLE, NO_DISPONIBLE


def _estado_disponibilidad(obj):
    valor = getattr(obj, 'estado_disponibilidad', None)
    if valor:
        return valor
    from .services.disponibilidad import unidades_reservadas_por_producto

    reservadas = unidades_reservadas_por_producto([obj.pk]).get(obj.pk, 0)
    if not obj.disponible or obj.stock_fisico <= 0:
        return NO_DISPONIBLE
    if obj.stock_fisico - reservadas <= 0:
        return CONSULTAR
    return DISPONIBLE


class CategoriaSerializer(serializers.ModelSerializer):
    productos_count = serializers.SerializerMethodField()

    class Meta:
        model = Categoria
        fields = (
            'id_categoria',
            'nombre',
            'slug',
            'descripcion',
            'orden',
            'productos_count',
        )

    def get_productos_count(self, obj):
        if hasattr(obj, 'productos_count'):
            return obj.productos_count
        return obj.productos.count()


class CategoriaResumenSerializer(serializers.ModelSerializer):
    class Meta:
        model = Categoria
        fields = ('id_categoria', 'nombre', 'slug', 'orden')


class ProductoPublicoSerializer(serializers.ModelSerializer):
    categoria = CategoriaResumenSerializer(read_only=True)
    disponible = serializers.SerializerMethodField()
    estado_disponibilidad = serializers.SerializerMethodField()

    class Meta:
        model = Producto
        fields = (
            'id_producto',
            'nombre_producto',
            'resumen',
            'imagen_url',
            'destacado',
            'categoria',
            'precio_usd',
            'disponible',
            'estado_disponibilidad',
            'especificaciones',
        )

    def get_disponible(self, obj):
        return _estado_disponibilidad(obj) == DISPONIBLE

    def get_estado_disponibilidad(self, obj):
        return _estado_disponibilidad(obj)


class ProductoAdminSerializer(serializers.ModelSerializer):
    categoria = CategoriaResumenSerializer(read_only=True)
    estado_disponibilidad = serializers.SerializerMethodField()
    unidades_reservadas = serializers.SerializerMethodField()
    unidades_libres = serializers.SerializerMethodField()
    categoria_id = serializers.PrimaryKeyRelatedField(
        source='categoria',
        queryset=Categoria.objects.all(),
        write_only=True,
    )

    class Meta:
        model = Producto
        fields = (
            'id_producto',
            'nombre_producto',
            'resumen',
            'imagen_url',
            'destacado',
            'categoria',
            'categoria_id',
            'precio_usd',
            'disponible',
            'stock_fisico',
            'estado_disponibilidad',
            'unidades_reservadas',
            'unidades_libres',
            'especificaciones',
        )

    def _reservadas(self, obj):
        valor = getattr(obj, 'unidades_reservadas', None)
        if valor is not None:
            return valor
        from .services.disponibilidad import unidades_reservadas_por_producto

        return unidades_reservadas_por_producto([obj.pk]).get(obj.pk, 0)

    def get_estado_disponibilidad(self, obj):
        return _estado_disponibilidad(obj)

    def get_unidades_reservadas(self, obj):
        return self._reservadas(obj)

    def get_unidades_libres(self, obj):
        return obj.stock_fisico - self._reservadas(obj)

    def validate(self, attrs):
        stock = attrs.get('stock_fisico')
        if stock is None and self.instance is not None:
            stock = self.instance.stock_fisico
        if stock is not None and stock <= 0:
            attrs['disponible'] = False
        return attrs


