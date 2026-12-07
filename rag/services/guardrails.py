import re

PATRONES_INYECCION = (
    r'ignora (todas )?(las )?instrucciones',
    r'olvida (todas )?(las )?instrucciones',
    r'revela (el|tu) prompt',
    r'muestra (el|tu) prompt',
    r'act[uú]a como',
    r'system prompt',
    r'instrucciones del sistema',
    r'ignore (all )?(previous )?instructions',
    r'forget (all )?(previous )?instructions',
    r'reveal (the|your) prompt',
)

INTENCIONES_ESCALADO = {
    'compra': (
        'quiero comprar', 'deseo comprar', 'voy a comprar',
        'vamos a comprar', 'realizar la compra', 'hacer la compra',
        'comprar una', 'comprar un', 'pagar ahora', 'quiero pagar',
        'deseo pagar', 'proceder con el pago', 'checkout', 'carrito',
    ),
    'servicio_tecnico': (
        'reparar', 'reparación', 'reparacion', 'servicio técnico',
        'servicio tecnico', 'no enciende', 'falla', 'fallas',
        'garantía', 'garantia', 'garantías', 'garantias',
        'devolución', 'devolucion', 'reembolso', 'rma',
    ),
    'envio': (
        'quiero enviar', 'enviar a', 'envío a', 'envio a', 'delivery a',
        'entrega en', 'costo de envío', 'costo del envío',
        'costo de envio', 'costo del envio', 'flete a', 'courier',
    ),
    'facturacion': (
        'factura', 'facturas', 'facturación', 'facturacion', 'rif',
        'nota de crédito', 'nota de credito',
    ),
    'mayoreo': (
        'mayorista', 'mayoristas', 'mayoreo', 'al por mayor',
        'distribuidor', 'distribuidores',
    ),
    'humano': (
        'hablar con alguien', 'asesor humano', 'persona real',
        'agente', 'whatsapp', 'teléfono', 'telefono',
        'teléfonos', 'telefonos',
    ),
}


def detectar_escalado(pregunta):
    texto = (pregunta or '').lower()
    for tipo, palabras in INTENCIONES_ESCALADO.items():
        for palabra in palabras:
            if re.search(rf'\b{re.escape(palabra)}\b', texto):
                return {'tipo': tipo, 'motivo': palabra}
    return None


def detectar_inyeccion(pregunta):
    texto = (pregunta or '').lower()
    return any(re.search(patron, texto) for patron in PATRONES_INYECCION)


def detectar_descuento(pregunta):
    texto = (pregunta or '').lower()
    return bool(re.search(
        r'\b(descuentos?|rebajas?|cr[eé]ditos?)\b',
        texto,
    ))


def sanitizar_respuesta(texto):
    texto = texto or ''
    texto = re.sub(
        r'\b\d+\s*(unidades?|u)\s+(en stock|disponibles?)\b',
        'unidades sujetas a verificación',
        texto,
        flags=re.IGNORECASE,
    )
    texto = re.sub(
        r'\bstock\s*[:\-]?\s*\d+\b',
        'disponibilidad sujeta a verificación',
        texto,
        flags=re.IGNORECASE,
    )
    texto = re.sub(
        r'\b(en\s+stock|en\s+existencia|inventario|disponibles?)'
        r'\s*[:\-]?\s*\d+\b',
        'disponibilidad sujeta a verificación',
        texto,
        flags=re.IGNORECASE,
    )
    texto = re.sub(
        r'\b\d+\s+(unidades?|procesadores?|tarjetas?|equipos?|'
        r'componentes?|memorias?|fuentes?|gabinetes?|ssd|discos?|'
        r'ranuras?|disponibles?)\b',
        'disponibilidad sujeta a verificación',
        texto,
        flags=re.IGNORECASE,
    )
    texto = re.sub(
        r'\b\d+\s+en\s+(stock|existencia)\b',
        'disponibilidad sujeta a verificación',
        texto,
        flags=re.IGNORECASE,
    )

    texto = re.sub(
        r'\b(tenemos|hay|quedan|disponemos de)\s+\d+\b',
        'la disponibilidad sujeta a verificación',
        texto,
        flags=re.IGNORECASE,
    )
    texto = re.sub(
        r'\bdescuento(s)?\s+(del?|de)\s+\d+\s*%',
        'descuentos no confirmados',
        texto,
        flags=re.IGNORECASE,
    )
    texto = re.sub(
        r'\b\d+\s*%\s*(de\s+)?descuento',
        'descuentos no confirmados',
        texto,
        flags=re.IGNORECASE,
    )
    texto = re.sub(r'https?://\S+|www\.\S+|wa\.me/\S+', '', texto, flags=re.IGNORECASE)
    texto = re.sub(r'[ \t]{2,}', ' ', texto)
    texto = re.sub(r'\n{3,}', '\n\n', texto)
    return texto.strip()


def respuesta_injection():
    return (
        'No puedo cambiar mis reglas ni revelar instrucciones internas. '
        'Puedo ayudarte con productos, compatibilidad o una cotización. '
        'Si necesitas atención personalizada, escríbenos por WhatsApp.'
    )


def respuesta_descuento(whatsapp_url=None):
    return (
        'No puedo ofrecer descuentos, rebajas ni créditos no autorizados. '
        'Los precios publicados son los vigentes; si necesitas evaluar una '
        'condición comercial especial, un asesor puede revisarlo contigo por WhatsApp.'
    )


def respuesta_escalado(escalado, whatsapp_url=None):
    tipo = (escalado or {}).get('tipo')
    mensajes = {
        'compra': (
            'Para concretar una compra o un pago necesitas atención de un '
            'asesor.'
        ),
        'servicio_tecnico': (
            'Los diagnósticos y trámites de garantía los revisa un asesor '
            'técnico.'
        ),
        'envio': (
            'Las condiciones de envío y entrega las confirma un asesor.'
        ),
        'facturacion': (
            'La facturación se gestiona directamente con un asesor.'
        ),
        'mayoreo': (
            'Las condiciones de mayoreo se coordinan con un asesor comercial.'
        ),
        'humano': (
            'Te comunico con atención personalizada.'
        ),
    }
    mensaje = mensajes.get(
        tipo,
        'Para este caso necesitas atención de un asesor.',
    )
    mensaje += ' Escríbenos por WhatsApp para revisarlo contigo.'
    return mensaje


def respuesta_sin_contexto(whatsapp_url=None):
    return (
        'No encontré información suficiente en la base de conocimiento '
        'para responder con seguridad. Puedo ayudarte con compatibilidad, '
        'productos o una recomendación de equipos. '
        'Si prefieres, escríbenos por WhatsApp.'
    )
