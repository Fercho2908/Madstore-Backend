from pathlib import Path

from django.apps import apps
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from langchain_text_splitters import RecursiveCharacterTextSplitter

from rag.embeddings import embed_texts
from rag.models import DocumentoRAG
from catalogo.services.disponibilidad import reserva_horas

KNOWLEDGE_BASE_FILES = {
    'hardware_especificaciones.md': {
        'tipo_doc': DocumentoRAG.TipoDocumento.HARDWARE.value,
        'titulo': 'Hardware y especificaciones',
    },
    'reglas_compatibilidad.md': {
        'tipo_doc': DocumentoRAG.TipoDocumento.REGLA.value,
        'titulo': 'Reglas de compatibilidad',
    },
    'politicas_negocio.md': {
        'tipo_doc': DocumentoRAG.TipoDocumento.POLITICA.value,
        'titulo': 'Políticas comerciales',
    },
    'preguntas_frecuentes.md': {
        'tipo_doc': DocumentoRAG.TipoDocumento.FAQ.value,
        'titulo': 'Preguntas frecuentes',
    },
}


class Command(BaseCommand):
    help = 'Carga y vectoriza la base de conocimientos en la tabla DocumentoRAG.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Solo lee y fragmenta los archivos, sin llamar a la API ni escribir en la BD.',
        )
        parser.add_argument(
            '--file',
            action='append',
            dest='files',
            metavar='ARCHIVO',
            help='Procesa solo el archivo indicado. Se puede repetir la opción.',
        )
        parser.add_argument(
            '--reset',
            action='store_true',
            help='Elimina todos los documentos RAG antes de cargar.',
        )

    def handle(self, *args, **options):
        selected_files = self._selected_files(options['files'])
        knowledge_base_dir = (
            Path(apps.get_app_config('rag').path) / 'knowledge_base'
        )

        splitter = RecursiveCharacterTextSplitter(
            chunk_size=400,
            chunk_overlap=60,
            separators=['\n\n', '\n', '. ', ' ', ''],
        )

        documents = []
        counts = {}

        for filename in selected_files:
            path = knowledge_base_dir / filename
            if not path.exists():
                raise CommandError(f'No existe el archivo de conocimiento: {path}')

            text = path.read_text(encoding='utf-8').strip()
            text = text.replace('{RESERVA_HORAS}', str(reserva_horas()))
            if not text:
                raise CommandError(f'El archivo está vacío: {filename}')

            chunks = [
                chunk.strip()
                for chunk in splitter.split_text(text)
                if chunk.strip()
            ]
            if not chunks:
                raise CommandError(f'No se generaron fragmentos para: {filename}')

            metadata = KNOWLEDGE_BASE_FILES[filename]
            total = len(chunks)
            for index, chunk in enumerate(chunks, start=1):
                documents.append({
                    'titulo': f'{metadata["titulo"]} [chunk {index}/{total}]',
                    'tipo_doc': metadata['tipo_doc'],
                    'contenido_texto': chunk,
                })

            counts[filename] = total
            self.stdout.write(f'{filename}: {total} fragmentos')

        if options['dry_run']:
            self.stdout.write(self.style.SUCCESS(
                f'Dry-run completado: {len(documents)} fragmentos listos para vectorizar.'
            ))
            return

        try:
            vectors = embed_texts([doc['contenido_texto'] for doc in documents])
        except Exception as exc:
            raise CommandError(
                f'No se pudieron generar los embeddings: {exc}'
            ) from exc

        records = [
            DocumentoRAG(
                titulo=doc['titulo'],
                tipo_doc=doc['tipo_doc'],
                contenido_texto=doc['contenido_texto'],
                embedding_vector=vector,
            )
            for doc, vector in zip(documents, vectors)
        ]

        with transaction.atomic():
            if options['reset']:
                DocumentoRAG.objects.all().delete()

            for filename in selected_files:
                prefix = f'{KNOWLEDGE_BASE_FILES[filename]["titulo"]} [chunk '
                DocumentoRAG.objects.filter(titulo__startswith=prefix).delete()

            DocumentoRAG.objects.bulk_create(records, batch_size=100)

        total_files = len(counts)
        self.stdout.write(self.style.SUCCESS(
            f'Carga completada: {len(records)} fragmentos vectorizados '
            f'desde {total_files} archivo(s).'
        ))

    def _selected_files(self, requested_files):
        if not requested_files:
            return list(KNOWLEDGE_BASE_FILES)

        unknown = sorted(set(requested_files) - set(KNOWLEDGE_BASE_FILES))
        if unknown:
            raise CommandError(
                'Archivos desconocidos: '
                f'{", ".join(unknown)}. Opciones: {", ".join(KNOWLEDGE_BASE_FILES)}'
            )

        return [name for name in KNOWLEDGE_BASE_FILES if name in requested_files]
