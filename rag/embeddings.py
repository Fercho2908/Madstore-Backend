import logging
import re
import time
from functools import lru_cache

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from google import genai
from google.genai import types
from google.genai.errors import APIError

logger = logging.getLogger(__name__)

RETRYABLE_CODES = {429, 500, 502, 503, 504}
RETRY_IN_RE = re.compile(r'retry in (\d+(?:\.\d+)?)s', re.IGNORECASE)
RETRY_DELAY_RE = re.compile(r"'retryDelay':\s*'(\d+(?:\.\d+)?)s'")


def _max_attempts():
    return max(1, int(getattr(settings, 'EMBEDDING_MAX_ATTEMPTS', 2)))


class EmbeddingError(Exception):
    pass


@lru_cache(maxsize=1)
def _get_client():
    if not settings.EMBEDDING_API_KEY:
        raise ImproperlyConfigured(
            'Falta EMBEDDING_API_KEY en el entorno. Configura la clave de Google AI Studio.'
        )
    timeout_ms = int(getattr(settings, 'EMBEDDING_TIMEOUT_MS', 15000))
    http_options = types.HttpOptions(
        timeout=timeout_ms,
        retry_options=types.HttpRetryOptions(attempts=1),
    )
    return genai.Client(
        api_key=settings.EMBEDDING_API_KEY,
        http_options=http_options,
    )


def _build_config(task_type=None):
    return types.EmbedContentConfig(
        task_type=task_type or settings.EMBEDDING_TASK_TYPE,
        output_dimensionality=settings.EMBEDDING_DIMENSIONS,
    )


def _iter_batches(items, size):
    for start in range(0, len(items), size):
        yield items[start:start + size]


def _retry_delay(exc, attempt):
    text = str(exc)
    for pattern in (RETRY_IN_RE, RETRY_DELAY_RE):
        match = pattern.search(text)
        if match:
            return min(float(match.group(1)), 5.0)
    return min(2 ** attempt, 5)


def _embed_batch(client, batch, config):
    max_attempts = _max_attempts()
    for attempt in range(1, max_attempts + 1):
        try:
            return client.models.embed_content(
                model=settings.EMBEDDING_MODEL,
                contents=batch,
                config=config,
            )
        except APIError as exc:
            if exc.code not in RETRYABLE_CODES or attempt == max_attempts:
                raise
            delay = _retry_delay(exc, attempt)
            logger.warning(
                'Error %s de embeddings; reintentando en %.1f s (intento %d/%d).',
                exc.code,
                delay,
                attempt,
                max_attempts,
            )
            time.sleep(delay)


def embed_texts(texts, task_type=None):
    texts = list(texts)
    if not texts:
        return []

    client = _get_client()
    config = _build_config(task_type)
    vectors = []

    for batch in _iter_batches(texts, settings.EMBEDDING_BATCH_SIZE):
        response = _embed_batch(client, batch, config)
        embeddings = response.embeddings or []
        if len(embeddings) != len(batch):
            raise EmbeddingError(
                'La API devolvió una cantidad de embeddings distinta a la solicitada.'
            )

        for embedding in embeddings:
            values = list(embedding.values or [])
            if len(values) != settings.EMBEDDING_DIMENSIONS:
                raise EmbeddingError(
                    'Dimensión inesperada: se esperaban '
                    f'{settings.EMBEDDING_DIMENSIONS} valores y se recibieron {len(values)}.'
                )
            vectors.append(values)

    return vectors
