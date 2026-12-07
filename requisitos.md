### **1. Requisitos Funcionales (RF)**

| Código | Categoría | Nombre del Requisito | Descripción | Prioridad |
| :--- | :--- | :--- | :--- | :--- |
| **RF-01** | **Gestión de Catálogo** | Registro y Categorización de Productos | El sistema debe permitir registrar, actualizar, consultar y categorizar productos tecnológicos (procesadores, placas madre, GPU, RAM, fuentes de poder, periféricos y equipos) con sus especificaciones técnicas detalladas. | **Alta** |
| **RF-02** | **Gestión de Inventario** | Disponibilidad General | El sistema debe consultar la disponibilidad de inventario desde la base de datos y confirmar la existencia general al cliente sin revelar la cantidad numérica exacta existente en stock. | **Alta** |
| **RF-03** | **Motor RAG e IA** | Asistencia Conversacional en Lenguaje Natural | El sistema debe interpretar consultas en lenguaje natural y generar respuestas precisas sobre precios, especificaciones y recomendaciones utilizando una arquitectura RAG conectada al repositorio de conocimiento validado. | **Alta** |
| **RF-04** | **Motor RAG e IA** | Validación de Compatibilidad Técnica | El asistente inteligente debe verificar automáticamente la compatibilidad de componentes y sus especificaciones (sockets, tipos de RAM DDR4/DDR5, versión PCIe y vataje de fuente de poder). | **Alta** |
| **RF-05** | **Motor RAG e IA** | Aplicación de Políticas Comerciales y Límites | La IA debe restringir de forma estricta la concesión de descuentos o créditos no autorizados, la cotización de mercancía fuera de stock y la emisión de diagnósticos de servicio técnico presencial. | **Alta** |
| **RF-06** | **Atención al Cliente** | Respuesta a Preguntas Frecuentes (FAQ) | El sistema debe responder de manera autónoma a consultas recurrentes sobre ubicación física de la tienda, métodos de pago aceptados, servicio de ensamblaje y políticas de envío. | **Media** |
| **RF-07** | **Flujo Conversacional** | Límite de Interacciones y Filtrado | El asistente inteligente debe limitar su interacción para calificar la necesidad del usuario antes de proceder con el escalado. | **Media** |
| **RF-08** | **Derivación y Escalado** | Enrutamiento Directo a WhatsApp | El sistema debe generar y presentar al usuario un enlace directo personalizado para trasladar la conversación a WhatsApp con un asesor humano para el cierre de la compra. | **Alta** |
| **RF-09** | **Cotización y Venta** | Generación de Presupuestos Personalizados | El sistema debe permitir estructurar presupuestos preliminares de equipos a la medida según el uso pretendido (gaming, diseño, oficina) y el presupuesto disponible del cliente. | **Media** |
| **RF-10** | **Administración** | Panel de Control y Gestión de Conocimiento | El sistema debe proveer una interfaz administrativa para que el personal autorizado (Gerencia/Administración) actualice el catálogo, modifique precios y cargue nuevos documentos en la base de conocimiento RAG. | **Alta** |

---

### **2. Requisitos No Funcionales (RNF)**

| Código | Categoría | Nombre del Requisito | Descripción | Prioridad |
| :--- | :--- | :--- | :--- | :--- |
| **RNF-01** | **Rendimiento** | Tiempo de Respuesta del Asistente | La arquitectura RAG debe procesar la consulta, recuperar los datos relevantes y hacer el llamado al modelo de lenguaje para devolver la respuesta en un tiempo no mayor a 3 segundos. | **Alta** |
| **RNF-02** | **Seguridad** | Protección de Datos y Confidencialidad | La plataforma debe garantizar el cifrado de datos en tránsito (HTTPS/TLS) y almacenar de forma segura las credenciales de acceso, cumpliendo con el Artículo 60 de la CRBV y la Ley Especial contra los Delitos Informáticos. | **Alta** |
| **RNF-03** | **Disponibilidad** | Atención Continua (24/7) | El sistema debe mantenerse operativo, permitiendo la consulta de productos y especificaciones de forma ininterrumpida las 24 horas del día. | **Alta** |
| **RNF-04** | **Usabilidad** | Diseño Responsivo e Interfaz Intuitiva | La interfaz web debe adaptarse dinámicamente a dispositivos móviles (smartphones, tablets) y computadoras de escritorio, facilitando una navegación fluida. | **Alta** |
| **RNF-05** | **Integridad** | Consistencia de Datos (ACID) | Las operaciones sobre la base de datos deben garantizar el cumplimiento de las propiedades ACID para evitar inconsistencias en el catálogo y los precios. | **Alta** |
| **RNF-06** | **Mantenibilidad** | Arquitectura Modular y Estándar DRY | El backend desarrollado debe seguir el principio Don't Repeat Yourself (DRY) y una estructura modular, facilitando futuras actualizaciones del sistema. | **Media** |
| **RNF-07** | **Escalabilidad** | Capacidad de Carga Simultánea | El sistema debe ser capaz de procesar múltiples solicitudes concurrentes sin degradar el rendimiento, soportando picos de demanda superiores a 100 interacciones diarias. | **Media** |