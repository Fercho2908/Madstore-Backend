Tomando como referencia la identidad gráfica expuesta en la imagen publicitaria del negocio y los requisitos de usabilidad del sistema, a continuación se estructuran los **parámetros de diseño (UI/UX System)** para el desarrollo de la plataforma web profesional de **Mad Store Gamer**:

---

### **1. Paleta de Colores (Color System & Tokens)**

* **Rojo Eléctrico / Accent Principal (`#E50914` / `#D32F2F`):**
  * *Uso:* Botones principales de llamado a la acción (CTA) ("Oferta", "Cotizar"), franjas geométricas diagonales, distintivos de estado, bordes activos e iconos principales.
* **Negro Profundo / Surface Oscura (`#000000` / `#0B0B0B`):**
  * *Uso:* Barra superior de navegación (*Header*), pie de página (*Footer*), contorno de tipografías principales de alto impacto y fondos de contraste.
* **Gris Claro Poligonal / Fondo de Interfaz (`#F4F4F6` a `#F8F9FA`):**
  * *Uso:* Fondo general de la plataforma decorado con una textura de patrón geométrico/hexagonal tenue (*honeycomb texture*), aportando una estética *gaming/tech* limpia sin el deslumbramiento del blanco puro.
* **Blanco Puro (`#FFFFFF`):**
  * *Uso:* Contenedores de tarjetas de productos (*cards*), cajas de diálogo del chat de IA y tipografía sobre fondos oscuros.
* **Naranja Fuego / Gradients de Destacado (`#FF5722` a `#E50914`):**
  * *Uso:* Bloques de especificaciones técnicas prioritarias (ej. *"4.2 GHz TURBO"*, *"8x THREADS"*).

---

### **2. Sistema Tipográfico (Typography Hierarchy)**

* **Tipografía de Marca y Titulares (*Display Tech*):**
  * *Fuentes recomendadas:* **Orbitron**, **Rajdhani**, **Audiowide** o **Exo 2** (Google Fonts).
  * *Aplicación:* En mayúsculas (*uppercase*), peso *Bold/Black* (`700`/`900`), con una ligera sombra paralela o trazo exterior (*stroke*) oscuro para simular volumen tridimensional en títulos principales y banners.
* **Tipografía de Fichas y Especificaciones Técnicas (*Data Condensed*):**
  * *Fuentes recomendadas:* **Oswald**, **Montserrat Condensed** o **Anton**.
  * *Aplicación:* Peso pesado en texto corto para garantizar máxima legibilidad en listas de componentes (ej. *"Ryzen 5 3400G"*, *"8Gb Ram Ddr4"*, *"M.2 Nvme 256GB"*).
* **Tipografía de Cuerpo y Chatbot (*Body & UI*):**
  * *Fuentes recomendadas:* **Inter**, **Roboto** o **System UI**.
  * *Aplicación:* Peso *Regular/Medium* (`400`/`500`) para lecturas fluidas en el asistente conversacional y descripciones generales.

---

### **3. Iconografía y Componentes Visuales (UI Assets)**

* **Estilo de Iconos:**
  * Iconos vectoriales de trazo lineal delgado (*Line Art*) encerrados en marcos cuadrados con bordes redondeados para representar hardware: procesador (CPU), tarjeta gráfica (GPU), memoria RAM y almacenamiento M.2 SSD.
* **Tratamiento Gráfico de Productos (Hero & Catalog):**
  * Fotografías de componentes e imponentes gabinetes sin fondo (recortes PNG transparentes) acompañados de sombras suaves (*drop-shadows*) para dar sensación de flotación sobre los bloques diagonales.
* **Badges y Etiquetas Promocionales:**
  * Bloques rectangulares en color rojo brillante con tipografía blanca gruesa para indicar promociones ("Oferta") o la condición presencial ("TIENDA FÍSICA").

---

### **4. Arquitectura de Maquetación y Layout (Grid Responsivo)**

* **Header (Barra Superior Oscura):**
  * Identidad de marca centrada o a la izquierda con el logo *"≡ MAD STORE ≡"* flanqueado por líneas paralelas rojas y blancas sobre fondo negro sólido.
* **Banner Principal (Hero Section Asimétrico):**
  * División diagonal en ángulo de 45° que separa la sección izquierda (corte geométrico rojo con producto destacado) de la sección derecha (listado de especificaciones sobre fondo gris poligonal).
* **Módulo del Asistente Conversacional (Chat RAG):**
  * Ventana flotante en la esquina inferior derecha con encabezado en negro sólido (`#000000`), detalles en rojo y respuestas estructuradas en tarjetas blancas.
* **Pie de Página (Footer & Canales Directos):**
  * Franja negra inferior de alto contraste con botones redondeados para las redes sociales (`@MADSTORE_TIENDA`) y el enlace de contacto a WhatsApp (`0424-945 0963`).
* **Adaptabilidad Móvil (RNF-04):**
  * Reorganización en columna única para teléfonos inteligentes, apilando el encabezado, el banner de producto, las especificaciones y el botón directo a WhatsApp.

---