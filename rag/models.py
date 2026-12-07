from django.db import models
from pgvector.django import HnswIndex, VectorField


class DocumentoRAG(models.Model):
    class TipoDocumento(models.TextChoices):
        HARDWARE = 'HARDWARE', 'Especificación Técnica de Hardware'
        REGLA = 'REGLA', 'Regla de Compatibilidad'
        POLITICA = 'POLITICA', 'Política Comercial y de Negocio'
        FAQ = 'FAQ', 'Preguntas Frecuentes'

    id_documento = models.AutoField(primary_key=True)
    titulo = models.CharField(max_length=150)
    tipo_doc = models.CharField(
        max_length=50,
        choices=TipoDocumento.choices,
    )
    contenido_texto = models.TextField()
    embedding_vector = VectorField(dimensions=1536)
    fecha_carga = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'documento_rag'
        verbose_name = 'documento RAG'
        verbose_name_plural = 'documentos RAG'
        ordering = ['-fecha_carga']
        indexes = [
            HnswIndex(
                name='documento_rag_embedding_hnsw',
                fields=['embedding_vector'],
                m=16,
                ef_construction=64,
                opclasses=['vector_cosine_ops'],
            ),
        ]

    def __str__(self):
        return f'[{self.tipo_doc}] {self.titulo}'
