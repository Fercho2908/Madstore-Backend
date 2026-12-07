from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import CatalogoConfigView, CategoriaViewSet, ProductoViewSet

router = DefaultRouter()
router.register('categorias', CategoriaViewSet, basename='categoria')
router.register('productos', ProductoViewSet, basename='producto')

urlpatterns = [
    path('config/', CatalogoConfigView.as_view(), name='catalogo-config'),
    *router.urls,
]
