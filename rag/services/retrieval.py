import logging

from django.conf import settings
from pgvector.django import CosineDistance

from rag.embeddings import EmbeddingError, embed_texts
from rag.models import DocumentoRAG

logger = logging.getLogger(__name__)


def buscar_contexto(
    pregunta, top_k=None, max_distance=None,
    tipos_doc=None, excluir_tipos=None,
):
    top_k = top_k or settings.RAG_TOP_K
    max_distance = max_distance or settings.RAG_MAX_DISTANCE

    try:
        vector = embed_texts([pregunta], task_type='RETRIEVAL_QUERY')[0]
    except EmbeddingError as exc:
        logger.warning('No se pudo generar embedding de consulta: %s', exc)
        return []
    except Exception as exc:
        logger.warning('Error inesperado al recuperar contexto: %s', exc)
        return []

    qs = DocumentoRAG.objects.annotate(
        distancia=CosineDistance('embedding_vector', vector)
    ).filter(distancia__lte=max_distance)
    if tipos_doc:
        qs = qs.filter(tipo_doc__in=tipos_doc)
    if excluir_tipos:
        qs = qs.exclude(tipo_doc__in=excluir_tipos)
    documentos = (
        qs.order_by('distancia')
        .only('id_documento', 'titulo', 'tipo_doc', 'contenido_texto')[:top_k]
    )
    return [
        {
            'id_documento': documento.id_documento,
            'titulo': documento.titulo,
            'tipo_doc': documento.tipo_doc,
            'contenido': documento.contenido_texto,
            'distancia': float(documento.distancia),
            'fuente': documento.titulo,
        }
        for documento in documentos
    ]
