### **Actores del Sistema y Casos de Uso (UML)**

---

### **1. Identificación de Actores del Sistema**

| Actor | Tipo de Actor | Descripción y Rol Operativo |
| :--- | :--- | :--- |
| **Cliente / Usuario Web** | **Actor Principal (Externo)** | Usuario final que accede a la plataforma web para consultar productos, validar la compatibilidad de componentes para computadoras, solicitar presupuestos y realizar preguntas frecuentes. |
| **Administrador / Gerencia** | **Actor Secundario (Interno)** | Personal con credenciales elevadas encargado de actualizar el catálogo de productos, gestionar existencias/precios y alimentar la base de conocimiento del motor RAG. |
| **Personal de Ventas** | **Actor Secundario (Interno)** | Asesor humano que recibe al cliente en WhatsApp con la información precargada de la interacción para cerrar la transacción comercial. |
| **Motor de IA / Servidor RAG** | **Actor de Sistema (Servicio)** | Subsistema tecnológico que procesa las consultas en lenguaje natural, recupera el contexto vectorial y aplica las reglas de negocio. |

---

### **2. Catálogo de Casos de Uso (UML)**

* **`CU-01: Consultar Productos y Disponibilidad General`** *(Asociado a RF-01 y RF-02)*
  * **Propósito:** Permite al usuario explorar el catálogo técnico y verificar disponibilidad de stock sin exponer cifras absolutas.
* **`CU-02: Consultar Compatibilidad Técnica de Componentes`** *(Asociado a RF-03 y RF-04)*
  * **Propósito:** Evalúa la viabilidad de ensamblaje (Sockets de CPU, RAM, fuentes de poder y puertos PCIe).
* **`CU-03: Solicitar Recomendación y Cotización de PC`** *(Asociado a RF-09)*
  * **Propósito:** Genera una propuesta de configuración personalizada según el presupuesto disponible y el uso pretendido por el cliente (gaming, diseño, trabajo).
* **`CU-04: Responder Preguntas Frecuentes (FAQ)`** *(Asociado a RF-06)*
  * **Propósito:** Entrega respuestas automatizadas sobre ubicación física de la tienda en Maturín, métodos de pago, garantías y envíos.
* **`CU-05: Derivar Atención a WhatsApp con Asesor Humano`** *(Asociado a RF-07 y RF-08)*
  * **Propósito:** Filtra la consulta y genera un enlace personalizado hacia WhatsApp para el cierre de la compra.
* **`CU-06: Gestionar Catálogo e Inventario`** *(Asociado a RF-01 y RF-02)*
  * **Propósito:** Permite al Administrador registrar nuevos componentes, actualizar listas de precios e ingresar el stock en la base de datos.
* **`CU-07: Administrar Base de Conocimiento RAG`** *(Asociado a RF-10)*
  * **Propósito:** Permite subir manuales técnicos, documentos de compatibilidad y actualizar las políticas comerciales del asistente de IA.

---

### **3. Relaciones UML de Inclusión y Extensión**

#### **Relaciones de Inclusión (`<<include>>`)**
* **CU-02** *(Consultar Compatibilidad)* incluye de manera obligatoria la ejecución de *Validar Reglas Técnicas* y *Recuperar Contexto Vectorial (RAG)*.
* **CU-03** y **CU-04** incluyen *Recuperar Contexto Vectorial (RAG)* para garantizar que las respuestas provengan de la base de conocimiento oficial.
* **CU-05** *(Derivar a WhatsApp)* incluye *Generar Enlace Directo Personalizado* con la síntesis de la consulta previa.

#### **Relaciones de Extensión (`<<extend>>`)**
* **CU-05** *(Derivar a WhatsApp)* extiende opcionalmente a **CU-02** y **CU-03** cuando se confirma una intención de compra, cuando el cliente plantee una duda o problmática cuya complejidad requiere de atención humana o ha solicitado contactar con el personal de atención al cliente.

---

### **4. Fichas de Especificación Técnica de Casos de Uso Clave**

#### **Ficha Técnica: CU-02 (Consultar Compatibilidad Técnica)**
* **Actor Principal:** Cliente / Usuario Web.
* **Actores Secundarios:** Motor de IA / Servidor RAG.
* **Precondición:** El sistema debe contar con los *embeddings* de compatibilidad cargados en la base de datos.
* **Flujo Principal:**
  1. El cliente ingresa una consulta en lenguaje natural indicando los componentes deseados.
  2. El sistema recupera los datos vectoriales necesarios.
  3. El motor RAG evalúa las reglas de negocio e informa al usuario la viabilidad técnica.
* **Postcondición:** El usuario recibe una recomendación técnica fundamentada y libre de alucinaciones.

#### **Ficha Técnica: CU-05 (Derivar Atención a WhatsApp)**
* **Actor Principal:** Cliente / Usuario Web.
* **Actores Secundarios:** Personal de Ventas (Asesor Humano).
* **Precondición:** El usuario ha demostrado o confirmado una intención de compra, ha planteado una duda o problmática cuya complejidad requiere de atención humana o ha solicitado contactar con el personal de atención al cliente.
* **Flujo Principal:**
  1. El asistente de IA detecta el cumplimiento de la precondición de derivación de atención a WhatsApp.
  2. El sistema sintetiza los requerimientos del usuario y genera una URL de WhatsApp con el mensaje estructurado pre-cargado.
  3. El cliente hace clic en el botón y abre la conversación directa con el asesor humano.
* **Postcondición:** Se completa la transferencia sin perder el hilo conversacional técnico.
