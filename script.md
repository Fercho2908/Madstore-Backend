### **Prompt para OpenCode**

```markdown
# ESPECIFICACIÓN DE IMPLEMENTACIÓN: MOTOR RAG, INGESTA Y GUARDRAILS DE IA EN DJANGO + POSTGRESQL (PGVECTOR)

Actúa como un **Ingeniero de Software Senior especialista en IA Generativa y Django**. Debes verificar e implementar de punta a punta el módulo de **Motor RAG (Generación por Recuperación Aumentada)**, la **Ingesta de la Base de Conocimientos** y los **Guardrails de Inteligencia Artificial** para el proyecto del emprendimiento **Marco Díaz 3 (Mad Store Gamer)** en Maturín, estado Monagas.

---

## 1. CONTEXTO Y STACK TECNOLÓGICO
- **Backend:** Python / Django 
- **Base de Datos:** PostgreSQL con la extensión vectorial `pgvector`
- **Modelo de Lenguaje (LLM):** DeepSeek API utilizando el SDK de OpenAI. 
- **Modelo de Embeddings:** \`text-embedding-3-small\` (1536 dimensiones) o equivalente para generación de vectores en PostgreSQL.
- **Framework de Documentos:** LangChain (`RecursiveCharacterTextSplitter`)

---

## 2. PASO 1: CONFIGURACIÓN DE BASE DE DATOS Y MODELO (models.py)

1. En `settings.py`, asegura tener `'pgvector'` en `INSTALLED_APPS` y el backend de PostgreSQL en `DATABASES`.
2. Crea una migración vacía (`python manage.py makemigrations preventa --empty --name enable_pgvector`) e inyecta la operación `pgvector.django.VectorExtension()`.
3. En `preventa/models.py`, define el modelo `DocumentoRAG`:

```python
from django.db import models
from pgvector.django import VectorField, HnswIndex

class DocumentoRAG(models.Model):
    TIPO_DOC_CHOICES = [
        ('HARDWARE', 'Especificación Técnica de Hardware'),
        ('REGLA', 'Regla de Compatibilidad'),
        ('POLITICA', 'Política Comercial y de Negocio'),
        ('FAQ', 'Preguntas Frecuentes'),
    ]

    titulo = models.CharField(max_length=150)
    tipo_doc = models.CharField(max_length=30, choices=TIPO_DOC_CHOICES)
    contenido_texto = models.TextField()
    embedding_vector = VectorField(dimensions=1536)
    fecha_carga = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Documento RAG"
        verbose_name_plural = "Documentos RAG"
        indexes = [
            HnswIndex(
                name='doc_rag_vector_idx',
                fields=['embedding_vector'],
                m=16,
                ef_construction=64,
                opclasses=['vector_cosine_ops']
            )
        ]

    def __str__(self):
        return f"[{self.tipo_doc}] {self.titulo}"
```

---

## 3. PASO 2: ESTRUCTURA DE LA BASE DE CONOCIMIENTO Y SCRIPT DE INGESTA

### A. Archivos Fuente (`preventa/knowledge_base/`)
Crea la carpeta `preventa/knowledge_base/` con los siguientes archivos Markdown:
1. `hardware_especificaciones.md`: Catálogo con CPUs (AMD Ryzen/Intel), GPUs (NVIDIA RTX), Motherboards (AM4/LGA1700), RAM (DDR4/DDR5) y PSUs.
2. `reglas_compatibilidad.md`: Reglas de socket, vataje de fuentes y puertos PCIe.
3. `politicas_negocio.md`: Políticas POL_01 a POL_04 (descuentos, ocultamiento de stock exacto, servicio técnico y escalado a WhatsApp).
4. `preguntas_frecuentes.md`: Ubicación en Av. Miranda (Maturín), métodos de pago (Pago Móvil, efectivo USD, transferencias) y delivery/envíos.

### B. Management Command (`preventa/management/commands/load_knowledge_base.py`)
Implementa un comando ejecutable mediante `python manage.py load_knowledge_base`:
- Lee los archivos `.md`.
- Utiliza `RecursiveCharacterTextSplitter(chunk_size=400, chunk_overlap=60)`.
- Genera el *embedding* numérico de 1536 dimensiones para cada fragmento.
- Guarda el fragmento en la tabla `DocumentoRAG` a través del ORM de Django.

---

## 4. PASO 3: IMPLEMENTACIÓN DE GUARDRAILS DE IA EN TRES NIVELES

Crea el módulo `preventa/guardrails.py` con las siguientes protecciones obligatorias:

### Nivel 1: Guardrail de Entrada (Input Guardrail)
- **Prompt Injection:** Detecta y rechaza comandos de anulación (ej. *"ignora las instrucciones anteriores"*).
- **Servicio Técnico Físico (POL_03):** Si el usuario solicita reparación o diagnóstico de hardware averiado, responde inmediatamente indicando que debe acudir a la tienda física en la Av. Miranda de Maturín o contactar por Whatsapp.
- **Fuera de Ámbito:** Bloquea preguntas no relacionadas con productos o servicios específicos de la tienda.

### Nivel 2: Guardrail de Prompt y Políticas de Negocio (System Prompt)
El prompt del sistema enviado al LLM debe incluir estrictamente las políticas comerciales:
- **POL_01 (Descuentos):** Prohibición absoluta de alterar precios u ofrecer rebajas o créditos.
- **POL_02 (Inventario):** Confirmar disponibilidad general, pero NUNCA revelar la cifra numérica exacta del stock físico.
- **POL_03 (Servicio Técnico):** Prohibido dar asistencia técnica de fallas físicas.
- **POL_04 (Escalado):** El procesador es el ancla técnica. Tras detectar una clara intención de compra, una duda o problemática compleja, se debe derivar al cliente a WhatsApp.

### Nivel 3: Guardrail de Salida (Output Guardrail)
- **Máscara de Stock:** Limpia cualquier filtración accidental de cifras de inventario en el texto generado mediante Regex (ej. transforma *"tenemos 12 unidades"* a *"disponibilidad confirmada en tienda"*).
- **Control de Escalado:** Si se detecta una clara intención de compra, alguna duda o problemática compleja, anexa automáticamente el botón/enlace de derivación a WhatsApp con el mensaje precargado.

---

## 5. PASO 4: INTEGRACIÓN DEL MOTOR RAG EN LA VISTA DE DJANGO (views.py)

En `preventa/views.py`:
1. Recibe la consulta en lenguaje natural desde el frontend vía AJAX (`POST`).
2. Recupera o inicializa la sesión conversacional y el `contador_preguntas`.
3. Ejecuta el **Guardrail de Entrada**. Si falla, retorna el mensaje de bloqueo.
4. Genera el *embedding* de la pregunta del usuario.
5. Realiza la búsqueda semántica en PostgreSQL usando `CosineDistance('embedding_vector', query_embedding)[:3]`.
6. Concatena los fragmentos recuperados en el contexto y construye el mensaje para el LLM con el **System Prompt de Guardrails**.
7. Ejecuta la llamada al modelo de lenguaje.
8. Aplica el **Guardrail de Salida** sobre la respuesta generada.
9. Incrementa el contador de preguntas y retorna la respuesta en formato JSON (`{ "respuesta": ..., "contador": ..., "escalar_whatsapp": bool }`).

---

## 6. VALIDACIÓN Y CRITERIOS DE ACEPACIÓN
1. La migración de `pgvector` ejecuta `CREATE EXTENSION IF NOT EXISTS vector;` sin errores.
2. `python manage.py load_knowledge_base` se ejecuta limpiamente y puebla la tabla `preventa_documentorag`.
3. Al preguntar *¿Tienen 5 procesadores Ryzen 5 5600G en stock?*, la IA confirma disponibilidad pero NUNCA menciona el número de unidades en depósito (Cumplimiento POL_02).
4. Al preguntar *¿Me hacen un 10% de descuento?*, el sistema rechaza la solicitud de forma cortés (Cumplimiento POL_01).
5. Al detectar una clara intención de compra, alguna duda o problemática compleja, la respuesta incluye automáticamente la URL de derivación a WhatsApp (Cumplimiento POL_04).
```

---

### **Resumen del Flujo de Trabajo que ejecutará OpenCode**

1. **Configuración de la Base de Datos:** Activación de `pgvector` e instalación de modelos HNSW en PostgreSQL.
2. **Carga y Fragmentación:** Lectura de los archivos de conocimiento, fragmentación de 400 caracteres y vectorización de 1536 dimensiones.
3. **Filtros de Seguridad (Guardrails):** Aplicación de la política estricta de no revelar stock numérico, no otorgar descuentos, excluir soporte técnico físico y forzar la derivación a WhatsApp tras detectar una clara intención de compra, alguna duda o problemática compleja.