# Reglas de compatibilidad de componentes - Mad Store Gamer

Las siguientes reglas permiten verificar que los componentes de una configuración sean compatibles entre sí. El procesador es el ancla técnica de toda configuración: primero se elige el procesador y luego se seleccionan la tarjeta madre, la memoria, el almacenamiento, la tarjeta gráfica y la fuente de poder.

## 1. Compatibilidad de socket entre procesador y tarjeta madre

- AMD Ryzen 5 5600G, Ryzen 5 5600 y Ryzen 7 5700X usan socket AM4.
- AMD Ryzen 5 7600 y Ryzen 7 7700 usan socket AM5.
- Intel Core i5-12400F, i5-13400F e i7-12700F usan socket LGA1700.
- Un procesador AM4 solo funciona en una tarjeta madre AM4.
- Un procesador AM5 solo funciona en una tarjeta madre AM5.
- Un procesador LGA1700 solo funciona en una tarjeta madre LGA1700.
- Nunca se debe asumir que un socket es compatible por la marca o por la generación del procesador; siempre se verifica el socket exacto.

## 2. Compatibilidad de memoria RAM

- Las plataformas AM4 utilizan memoria DDR4.
- Las plataformas AM5 utilizan memoria DDR5.
- Las tarjetas madre LGA1700 pueden usar DDR4 o DDR5 según la versión específica del modelo. Una placa DDR4 no acepta módulos DDR5 y una placa DDR5 no acepta módulos DDR4.
- La memoria DDR4 y DDR5 tienen muescas diferentes y no son intercambiables físicamente.
- Se recomienda instalar la memoria en pares para aprovechar el modo dual channel.
- La cantidad máxima de memoria depende de la tarjeta madre y del procesador.
- Para gaming se recomienda un mínimo de 16 GB; para edición, diseño o streaming se recomienda 32 GB.

## 3. Compatibilidad de fuente de poder

- La fuente debe cubrir el consumo del procesador, la tarjeta gráfica y los demás componentes, con un margen de seguridad del 30 % al 40 %.
- Configuración con Ryzen 5 5600G sin tarjeta gráfica dedicada: fuente de 450 W a 500 W.
- Configuración con RTX 3060 12 GB, RTX 4060 8 GB o RX 6600 8 GB: fuente recomendada de 550 W 80 Plus Bronze.
- Configuración con RTX 4070 12 GB o procesadores de mayor consumo: fuente recomendada de 650 W 80 Plus Bronze o superior.
- Configuraciones de alto rendimiento con ampliaciones futuras: fuente de 750 W 80 Plus Gold.
- La fuente debe tener los conectores necesarios para la tarjeta gráfica y la tarjeta madre.
- Una fuente de menor potencia puede provocar apagados, inestabilidad o daños a largo plazo.

## 4. Compatibilidad de tarjeta gráfica y PCIe

- Una tarjeta gráfica PCIe 4.0 puede instalarse en una ranura PCIe 3.0; funciona, aunque puede perder una pequeña parte de rendimiento.
- Una tarjeta gráfica PCIe 3.0 puede instalarse en una ranura PCIe 4.0 o PCIe 5.0.
- La ranura PCIe principal de la tarjeta madre debe ser compatible con el tamaño físico de la tarjeta gráfica.
- Se debe verificar el largo de la tarjeta gráfica y el espacio disponible dentro del gabinete.
- La fuente debe tener los conectores de alimentación que requiere la tarjeta gráfica.
- Para gaming en 1080p se recomienda RTX 3060, RTX 4060 o RX 6600.
- Para gaming en 1440p, edición y diseño se recomienda RTX 4070 o superior.

## 5. Compatibilidad de almacenamiento

- Las ranuras M.2 deben coincidir con el tipo de SSD NVMe.
- Un SSD NVMe PCIe 4.0 funciona en una ranura PCIe 3.0, pero a velocidad de PCIe 3.0.
- Un SSD SATA de 2.5 pulgadas requiere un puerto SATA y espacio en el gabinete.
- Se recomienda un SSD NVMe para el sistema operativo y los programas principales.
- Para almacenamiento secundario se puede usar un SSD SATA o un disco mecánico.

## 6. Compatibilidad de gabinete y refrigeración

- Un gabinete ATX acepta tarjetas madre ATX, Micro-ATX y Mini-ITX.
- Un gabinete Micro-ATX acepta tarjetas madre Micro-ATX y Mini-ITX.
- Un gabinete Mini-ITX acepta únicamente tarjetas madre Mini-ITX.
- Se debe verificar la altura del disipador del procesador y el largo de la tarjeta gráfica.
- El refrigerador debe incluir soporte para el socket del procesador.
- Un procesador de alto consumo requiere un disipador o refrigeración líquida adecuada.
- Un buen flujo de aire en el gabinete ayuda a mantener temperaturas estables.

## 7. Compatibilidad de BIOS

- Algunas tarjetas madre AM4 con chipset B550 o A520 pueden requerir una actualización de BIOS para reconocer procesadores Ryzen 5000.
- Las tarjetas madre AM5 pueden requerir actualización de BIOS para procesadores recientes.
- Las tarjetas madre LGA1700 pueden requerir actualización de BIOS para procesadores de 13.ª o 14.ª generación.
- Si la placa no enciende con el procesador instalado, se debe verificar la compatibilidad y la versión de BIOS antes de concluir que algún componente está defectuoso.

## 8. Cuellos de botella y equilibrio de la configuración

- El procesador es el ancla técnica: una tarjeta gráfica muy potente con un procesador muy limitado puede generar cuello de botella.
- Para gaming 1080p se recomienda equilibrar procesador y tarjeta gráfica de gama media.
- Para edición, diseño y streaming se recomienda priorizar núcleos e hilos del procesador y cantidad de memoria RAM.
- Para oficina y hogar se puede usar un procesador con gráficos integrados y prescindir de tarjeta gráfica dedicada.
- Siempre se debe preguntar el uso pretendido y el presupuesto antes de recomendar una configuración.

## 9. Reglas de atención y derivación

- Si el cliente reporta fallas físicas, diagnóstico de hardware averiado o reparación, no se debe dar asistencia técnica remota. Se debe indicar que acuda a la tienda física en la Av. Miranda de Maturín o contacte por WhatsApp.
- Si el cliente muestra una clara intención de compra, una duda compleja o una problemática que requiere revisión humana, se debe derivar a WhatsApp.
- Nunca se debe revelar la cantidad exacta de unidades disponibles en inventario.
- No se deben ofrecer descuentos ni modificar precios.
