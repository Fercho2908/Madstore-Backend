import re
import unicodedata

from django.db.models import Q
from django.utils.text import slugify

from catalogo.models import Producto
from catalogo.services.disponibilidad import con_disponibilidad


def _disponibles(qs):
    return con_disponibilidad(
        qs.filter(disponible=True, stock_fisico__gt=0)
    ).filter(unidades_libres__gt=0)

KEYWORDS_CATALOGO = (
    'disponible', 'disponibles', 'tienen', 'tienes', 'hay', 'modelo',
    'modelos', 'laptop', 'laptops', 'portatil', 'portátiles', 'portatiles',
    'notebook', 'notebooks', 'computadora', 'computadoras', 'computador',
    'computadores', 'escritorio', 'precio', 'precios', 'catalogo', 'catálogo',
    'inventario', 'equipo', 'equipos',
)

CATEGORIAS_POR_KEYWORD = {
    'laptop': (
        'laptop', 'laptops', 'portatil', 'portátiles', 'portatiles',
        'notebook', 'notebooks',
    ),
    'pc de escritorio': (
        'pc de escritorio', 'computadora de escritorio',
        'computador de escritorio', 'desktop', 'torre', 'all in one',
        'todo en uno',
    ),
}

ALIAS_CATEGORIAS = {
    'laptop': ('laptop', 'laptops'),
    'pc de escritorio': ('pc de escritorio', 'pcs de escritorio'),
}

IGNORAR_TOKENS = {
    'disponible', 'disponibles', 'tienen', 'tienes', 'modelos', 'modelo',
    'precio', 'precios', 'catalogo', 'inventario', 'cuales', 'quiero',
    'para', 'como', 'hola', 'buenas', 'alguno', 'alguna', 'algunos',
    'algunas', 'recomienda', 'recomiendas',
}


def _normalizar(texto):
    texto = unicodedata.normalize('NFKD', (texto or '').lower())
    return ''.join(ch for ch in texto if not unicodedata.combining(ch))


def _contiene_palabra(texto, palabra):
    return bool(re.search(r'\b' + re.escape(palabra) + r'\b', texto))


def detectar_consulta_catalogo(pregunta):
    texto = _normalizar(pregunta)
    if not any(_contiene_palabra(texto, p) for p in KEYWORDS_CATALOGO):
        if not re.search(r'\bpc\b', texto):
            return None

    categorias = []
    for categoria, palabras in CATEGORIAS_POR_KEYWORD.items():
        if any(_contiene_palabra(texto, p) for p in palabras):
            categorias.append(categoria)
    if re.search(r'\bpc\b', texto) and 'pc de escritorio' not in categorias:
        categorias.append('pc de escritorio')

    return {'categorias': categorias, 'texto': texto}


def _categoria_coincide(producto, categoria):
    nombre = _normalizar(producto.categoria.nombre)
    alias = ALIAS_CATEGORIAS.get(categoria, (categoria,))
    if any(_contiene_palabra(nombre, item) for item in alias):
        return True
    tipo_equipo = (producto.especificaciones or {}).get('tipo_equipo')
    if categoria == 'laptop' and tipo_equipo == 'laptop':
        return True
    if categoria == 'pc de escritorio' and tipo_equipo == 'escritorio':
        return True
    return False


def _coincide_producto(producto, consulta):
    texto = consulta['texto']
    categorias = consulta['categorias']
    nombre = _normalizar(producto.nombre_producto)
    categoria_nombre = _normalizar(producto.categoria.nombre)
    resumen = _normalizar(producto.resumen)
    specs = ' '.join(
        f'{k} {v}' for k, v in (producto.especificaciones or {}).items()
    ).lower()

    if categorias:
        if any(_categoria_coincide(producto, cat) for cat in categorias):
            return True
        # En consultas de equipos completos no mezclamos componentes por nombre.
        if 'laptop' in categorias or 'pc de escritorio' in categorias:
            return False
        return any(cat in categoria_nombre or cat in nombre or cat in resumen or cat in specs for cat in categorias)

    tokens = [t for t in re.findall(r'[a-záéíóúñü0-9]+', texto) if len(t) > 3]
    tokens = [t for t in tokens if t not in IGNORAR_TOKENS]
    if not tokens:
        return False
    haystack = f'{nombre} {categoria_nombre} {resumen} {specs}'
    return any(token in haystack for token in tokens)


def _filtro_categoria(categorias):
    filtro = Q()
    for categoria in categorias:
        alias = ALIAS_CATEGORIAS.get(categoria, (categoria,))
        for nombre in alias:
            filtro |= Q(categoria__nombre__iexact=nombre)
            filtro |= Q(categoria__slug=slugify(nombre))
    return filtro


def _filtrar_productos(qs, consulta, limite, limite_scan):
    vistos = set()
    coincidentes = []
    for producto in qs[:limite_scan]:
        if producto.id_producto in vistos or not _coincide_producto(producto, consulta):
            continue
        vistos.add(producto.id_producto)
        coincidentes.append(producto)
        if len(coincidentes) >= limite:
            break
    return coincidentes


def buscar_productos_catalogo(pregunta, limite=8):
    consulta = detectar_consulta_catalogo(pregunta)
    if consulta is None:
        return []

    qs = _disponibles(Producto.objects.all()).select_related('categoria')
    categorias = consulta['categorias']
    if categorias:
        qs = qs.filter(_filtro_categoria(categorias))

    only_fields = (
        'id_producto',
        'nombre_producto',
        'precio_usd',
        'resumen',
        'especificaciones',
        'disponible',
        'stock_fisico',
        'categoria__nombre',
        'categoria__orden',
    )
    qs = qs.order_by('categoria__orden', 'precio_usd', 'nombre_producto').only(
        *only_fields
    )
    limite_scan = max(limite * 5, 40)
    productos = _filtrar_productos(qs, consulta, limite, limite_scan)
    if len(productos) < limite and categorias:
        qs_fallback = (
            _disponibles(Producto.objects.all())
            .filter(_filtro_categoria(categorias))
            .select_related('categoria')
            .order_by('categoria__orden', 'precio_usd', 'nombre_producto')
            .only(*only_fields)
        )
        vistos = {p.id_producto for p in productos}
        for producto in qs_fallback[:limite_scan]:
            if producto.id_producto in vistos:
                continue
            if _coincide_producto(producto, consulta):
                productos.append(producto)
                vistos.add(producto.id_producto)
            if len(productos) >= limite:
                break
    return productos[:limite]


def buscar_demanda_insatisfecha(pregunta, limite=5):
    consulta = detectar_consulta_catalogo(pregunta)
    if consulta is None:
        return {'consulta': None, 'agotados': [], 'sin_coincidencia': False}

    only_fields = (
        'id_producto',
        'nombre_producto',
        'precio_usd',
        'resumen',
        'especificaciones',
        'disponible',
        'stock_fisico',
        'categoria__nombre',
        'categoria__orden',
    )
    limite_scan = max(limite * 5, 40)
    categorias = consulta['categorias']

    base = Producto.objects.select_related('categoria')
    if categorias:
        base = base.filter(_filtro_categoria(categorias))

    agotados_qs = base.filter(Q(disponible=False) | Q(stock_fisico__lte=0)).order_by(
        'categoria__orden', 'precio_usd', 'nombre_producto'
    ).only(*only_fields)
    agotados = _filtrar_productos(agotados_qs, consulta, limite, limite_scan)

    hay_disponibles = _filtrar_productos(
        _disponibles(base)
        .order_by('categoria__orden', 'precio_usd', 'nombre_producto')
        .only(*only_fields),
        consulta,
        1,
        limite_scan,
    )
    sin_coincidencia = not hay_disponibles and not agotados
    if sin_coincidencia and categorias:
        base_total = Producto.objects.select_related('categoria')
        agotados = _filtrar_productos(
            base_total.filter(Q(disponible=False) | Q(stock_fisico__lte=0))
            .order_by('categoria__orden', 'precio_usd', 'nombre_producto')
            .only(*only_fields),
            consulta,
            limite,
            limite_scan,
        )
        hay_disponibles = _filtrar_productos(
            _disponibles(base_total)
            .order_by('categoria__orden', 'precio_usd', 'nombre_producto')
            .only(*only_fields),
            consulta,
            1,
            limite_scan,
        )
        sin_coincidencia = not hay_disponibles and not agotados

    return {
        'consulta': consulta,
        'agotados': agotados,
        'sin_coincidencia': sin_coincidencia,
    }


def formatear_contexto_catalogo(productos):
    bloques = []
    for producto in productos:
        specs = producto.especificaciones or {}
        specs_clave = []
        for clave in ('cpu', 'gpu', 'ram', 'almacenamiento', 'pantalla', 'tipo_equipo'):
            valor = specs.get(clave)
            if valor:
                specs_clave.append(f'{clave}: {valor}')
        specs_txt = '; '.join(specs_clave) if specs_clave else 'sin especificaciones clave'
        bloques.append(
            f"[CATALOGO] {producto.nombre_producto}\n"
            f"Categoría: {producto.categoria.nombre}\n"
            f"Precio: ${producto.precio_usd} USD\n"
            f"Resumen: {producto.resumen or 'Sin resumen'}\n"
            f"Especificaciones: {specs_txt}\n"
            "Disponibilidad: sujeta a verificación con un asesor; no revelar cantidades exactas de stock."
        )
    return '\n\n'.join(bloques)


def formatear_lista_productos(productos):
    lineas = ['Estos productos podrían interesarte:']
    for producto in productos:
        lineas.append(
            f'• {producto.nombre_producto} — ${producto.precio_usd} USD'
        )
    return '\n'.join(lineas)
