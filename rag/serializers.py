from rest_framework import serializers

from .models import DocumentoRAG


class DocumentoRAGSerializer(serializers.ModelSerializer):
    class Meta:
        model = DocumentoRAG
        fields = (
            'id_documento',
            'titulo',
            'tipo_doc',
            'contenido_texto',
            'fecha_carga',
        )
        read_only_fields = fields


class DocumentoRAGCreateSerializer(serializers.Serializer):
    titulo = serializers.CharField(max_length=150)
    tipo_doc = serializers.ChoiceField(choices=DocumentoRAG.TipoDocumento.choices)
    contenido_texto = serializers.CharField()


class DocumentoRAGUpdateSerializer(serializers.Serializer):
    titulo = serializers.CharField(max_length=150, required=False)
    tipo_doc = serializers.ChoiceField(
        choices=DocumentoRAG.TipoDocumento.choices,
        required=False,
    )
    contenido_texto = serializers.CharField(required=False)


class DocumentoRAGUploadSerializer(serializers.Serializer):
    titulo = serializers.CharField(max_length=150)
    tipo_doc = serializers.ChoiceField(choices=DocumentoRAG.TipoDocumento.choices)
    archivo = serializers.FileField()

    def validate_archivo(self, archivo):
        if archivo.size > 2 * 1024 * 1024:
            raise serializers.ValidationError(
                'El archivo no puede superar 2 MB.'
            )
        if not archivo.name.lower().endswith(('.txt', '.md')):
            raise serializers.ValidationError(
                'Solo se aceptan archivos .txt o .md.'
            )
        return archivo


class ChatRequestSerializer(serializers.Serializer):
    pregunta = serializers.CharField(max_length=2000)
    sesion_id = serializers.UUIDField(required=False)
    reiniciar = serializers.BooleanField(required=False, default=False)
