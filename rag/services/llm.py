import json
import logging
from functools import lru_cache

from django.conf import settings
from openai import OpenAI

logger = logging.getLogger(__name__)


class GeminiError(Exception):
    pass


LLMError = GeminiError


@lru_cache(maxsize=1)
def _get_client():
    if not settings.DEEPSEEK_API:
        raise GeminiError('Falta DEEPSEEK_API en el entorno.')
    return OpenAI(
        api_key=settings.DEEPSEEK_API,
        base_url=settings.DEEPSEEK_URL,
        timeout=settings.DEEPSEEK_TIMEOUT_S,
        max_retries=getattr(settings, 'DEEPSEEK_MAX_RETRIES', 0),
    )


def _schema_text(response_schema):
    if response_schema is None:
        return ''
    if isinstance(response_schema, str):
        return response_schema
    try:
        return json.dumps(response_schema, ensure_ascii=False)
    except Exception:
        return str(response_schema)


def generar_texto(
    *,
    prompt,
    system_instruction=None,
    temperature=None,
    max_output_tokens=None,
    response_mime_type=None,
    response_schema=None,
):
    try:
        client = _get_client()
        sistema = system_instruction or ''
        if response_schema is not None:
            esquema = _schema_text(response_schema)
            sistema = (
                f'{sistema}\n\nResponde exclusivamente con JSON válido '
                f'que cumpla este esquema:\n{esquema}'
            ).strip()
        elif response_mime_type == 'application/json':
            sistema = (
                f'{sistema}\n\nResponde exclusivamente con JSON válido.'
            ).strip()

        messages = []
        if sistema:
            messages.append({'role': 'system', 'content': sistema})
        messages.append({'role': 'user', 'content': prompt})

        kwargs = {
            'model': settings.DEEPSEEK_MODEL,
            'messages': messages,
            'temperature': (
                settings.DEEPSEEK_TEMPERATURE
                if temperature is None
                else temperature
            ),
            'max_tokens': (
                settings.DEEPSEEK_MAX_TOKENS
                if max_output_tokens is None
                else max_output_tokens
            ),
        }
        if response_mime_type == 'application/json' or response_schema is not None:
            kwargs['response_format'] = {'type': 'json_object'}

        response = client.chat.completions.create(**kwargs)
        contenido = response.choices[0].message.content if response.choices else None
        texto = contenido.strip() if isinstance(contenido, str) else ''
        if not texto:
            raise GeminiError('DeepSeek devolvió una respuesta vacía.')
        return texto
    except GeminiError:
        raise
    except Exception as exc:
        logger.warning('Error llamando a DeepSeek: %s', exc)
        raise GeminiError('No se pudo obtener respuesta de DeepSeek.') from exc
