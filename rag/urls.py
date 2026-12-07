from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import ChatView, DocumentoRAGViewSet

router = DefaultRouter()
router.register('documentos', DocumentoRAGViewSet, basename='documento-rag')

urlpatterns = [
    path('consultar/', ChatView.as_view(), name='rag-consultar'),
] + router.urls
