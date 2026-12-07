from django.contrib import admin

from .models import Categoria, Producto


@admin.register(Categoria)
class CategoriaAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'slug', 'orden', 'descripcion')
    list_editable = ('orden',)
    search_fields = ('nombre', 'slug')
    prepopulated_fields = {'slug': ('nombre',)}


@admin.register(Producto)
class ProductoAdmin(admin.ModelAdmin):
    list_display = (
        'nombre_producto',
        'categoria',
        'precio_usd',
        'destacado',
        'disponible',
        'stock_fisico',
    )
    list_filter = ('categoria', 'destacado', 'disponible')
    search_fields = ('nombre_producto', 'resumen', 'categoria__nombre')
    list_select_related = ('categoria',)
    list_per_page = 25
    show_full_result_count = False

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .select_related('categoria')
            .defer('especificaciones', 'resumen', 'imagen_url')
        )
