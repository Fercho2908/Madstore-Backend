from django.db import transaction
from langchain_text_splitters import RecursiveCharacterTextSplitter

from rag.embeddings import embed_texts
from rag.models import DocumentoRAG

CHUNK_SIZE = 400
CHUNK_OVERLAP = 60


def fragmentar(contenido):
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
        separators=['\n\n', '\n', '. ', ' ', ''],
    )
    return [
        fragmento.strip()
        for fragmento in splitter.split_text(contenido)
        if fragmento.strip()
    ]


@transaction.atomic
def crear_documentos(*, titulo, tipo_doc, contenido):
    fragmentos = fragmentar(contenido)
    if not fragmentos:
        raise ValueError('El contenido está vacío.')

    vectores = embed_texts(fragmentos, task_type='RETRIEVAL_DOCUMENT')
    documentos = [
        DocumentoRAG(
            titulo=(
                titulo
                if len(fragmentos) == 1
                else f'{titulo} ({indice}/{len(fragmentos)})'
            ),
            tipo_doc=tipo_doc,
            contenido_texto=fragmento,
            embedding_vector=vector,
        )
        for indice, (fragmento, vector) in enumerate(
            zip(fragmentos, vectores),
            start=1,
        )
    ]
    return DocumentoRAG.objects.bulk_create(documentos)


@transaction.atomic
def revectorizar_documento(documento):
    vector = embed_texts(
        [documento.contenido_texto],
        task_type='RETRIEVAL_DOCUMENT',
    )[0]
    documento.embedding_vector = vector
    documento.save(update_fields=['embedding_vector', 'fecha_carga'])
    return documento


@transaction.atomic
def actualizar_documento(documento, **cambios):
    contenido = cambios.get('contenido_texto', documento.contenido_texto)
    for campo, valor in cambios.items():
        setattr(documento, campo, valor)
    vector = embed_texts([contenido], task_type='RETRIEVAL_DOCUMENT')[0]
    documento.embedding_vector = vector
    documento.save()
    return documento


def revectorizar_todos():
    documentos = list(DocumentoRAG.objects.all())
    if not documentos:
        return 0
    vectores = embed_texts(
        [documento.contenido_texto for documento in documentos],
        task_type='RETRIEVAL_DOCUMENT',
    )
    for documento, vector in zip(documentos, vectores):
        documento.embedding_vector = vector
    DocumentoRAG.objects.bulk_update(
        documentos,
        ['embedding_vector'],
    )
    return len(documentos)
