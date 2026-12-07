from rest_framework import filters, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from preventa.services.clientes import cliente_para_chat
from usuarios.permissions import EsAdministrador, EsPersonalInterno
from usuarios.roles import Rol, rol_de

from .models import DocumentoRAG
from .serializers import (
    ChatRequestSerializer,
    DocumentoRAGCreateSerializer,
    DocumentoRAGSerializer,
    DocumentoRAGUpdateSerializer,
    DocumentoRAGUploadSerializer,
)
from .services.chat import responder
from .services.ingesta import (
    actualizar_documento,
    crear_documentos,
    revectorizar_documento,
    revectorizar_todos as revectorizar_todos_service,
)


class ChatView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_scope = 'chat'

    def post(self, request):
        serializer = ChatRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if rol_de(request.user) in Rol.INTERNOS:
            raise PermissionDenied('El chat está disponible solo para clientes.')
        cliente = cliente_para_chat(request.user)
        if cliente is None:
            raise PermissionDenied(
                'El usuario no tiene un perfil de cliente vinculado.'
            )

        salida = responder(
            cliente=cliente,
            pregunta=serializer.validated_data['pregunta'],
            sesion_id=serializer.validated_data.get('sesion_id'),
            reiniciar=serializer.validated_data.get('reiniciar', False),
        )
        return Response(salida, status=status.HTTP_200_OK)


class DocumentoRAGViewSet(viewsets.ModelViewSet):
    queryset = DocumentoRAG.objects.defer('embedding_vector')
    permission_classes = [EsPersonalInterno]
    filter_backends = (filters.SearchFilter, filters.OrderingFilter)
    search_fields = ('titulo', 'contenido_texto')
    ordering_fields = ('fecha_carga', 'titulo', 'tipo_doc')

    def get_serializer_class(self):
        if self.action == 'create':
            return DocumentoRAGCreateSerializer
        if self.action in ('update', 'partial_update'):
            return DocumentoRAGUpdateSerializer
        if self.action == 'upload':
            return DocumentoRAGUploadSerializer
        return DocumentoRAGSerializer

    def get_permissions(self):
        if self.action == 'destroy':
            return [EsAdministrador()]
        return [EsPersonalInterno()]

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            documentos = crear_documentos(
                titulo=data['titulo'],
                tipo_doc=data['tipo_doc'],
                contenido=data['contenido_texto'],
            )
        except Exception as exc:
            raise ValidationError(
                f'No se pudo crear el documento: {exc}'
            ) from exc
        output = DocumentoRAGSerializer(documentos, many=True)
        return Response(output.data, status=status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        parcial = kwargs.pop('partial', False)
        documento = self.get_object()
        serializer = self.get_serializer(data=request.data, partial=parcial)
        serializer.is_valid(raise_exception=True)
        try:
            documento = actualizar_documento(
                documento,
                **serializer.validated_data,
            )
        except Exception as exc:
            raise ValidationError(
                f'No se pudo actualizar el documento: {exc}'
            ) from exc
        return Response(DocumentoRAGSerializer(documento).data)

    def partial_update(self, request, *args, **kwargs):
        kwargs['partial'] = True
        return self.update(request, *args, **kwargs)

    @action(
        detail=False,
        methods=['post'],
        parser_classes=[MultiPartParser, FormParser],
    )
    def upload(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            contenido = data['archivo'].read().decode('utf-8')
        except UnicodeDecodeError as exc:
            raise ValidationError(
                'El archivo debe estar codificado en UTF-8.'
            ) from exc
        try:
            documentos = crear_documentos(
                titulo=data['titulo'],
                tipo_doc=data['tipo_doc'],
                contenido=contenido,
            )
        except Exception as exc:
            raise ValidationError(
                f'No se pudo cargar el archivo: {exc}'
            ) from exc
        return Response(
            DocumentoRAGSerializer(documentos, many=True).data,
            status=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=['post'])
    def revectorizar(self, request, pk=None):
        documento = self.get_object()
        try:
            documento = revectorizar_documento(documento)
        except Exception as exc:
            raise ValidationError(
                f'No se pudo revectorizar: {exc}'
            ) from exc
        return Response(DocumentoRAGSerializer(documento).data)

    @action(detail=False, methods=['post'], url_path='revectorizar-todos')
    def revectorizar_todos(self, request):
        try:
            cantidad = revectorizar_todos_service()
        except Exception as exc:
            raise ValidationError(
                f'No se pudo revectorizar: {exc}'
            ) from exc
        return Response({'documentos_revectorizados': cantidad})
