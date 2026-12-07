from collections import defaultdict

from catalogo.models import Producto

TIPOS = ('cpu', 'motherboard', 'ram', 'storage', 'gpu', 'psu', 'case', 'cooler')

MAPEO_CATEGORIAS = {
    'procesadores': 'cpu',
    'tarjetas madre': 'motherboard',
    'tarjetas graficas': 'gpu',
    'tarjetas gráficas': 'gpu',
    'memoria ram': 'ram',
    'almacenamiento': 'storage',
    'fuentes de poder': 'psu',
    'gabinetes': 'case',
    'refrigeracion': 'cooler',
    'refrigeración': 'cooler',
}


def tipo_componente(producto):
    especificaciones = producto.especificaciones or {}
    tipo = especificaciones.get('tipo_componente')
    if tipo in TIPOS:
        return tipo
    return MAPEO_CATEGORIAS.get(producto.categoria.nombre.lower())


def _spec(producto, clave, default=None):
    return (producto.especificaciones or {}).get(clave, default)


def _normalizar_version(valor):
    if valor is None:
        return None
    texto = str(valor).strip()
    if not texto:
        return None
    try:
        return float(texto)
    except ValueError:
        return None


def _consumo_estimado(cpu, gpu):
    cpu_tdp = _spec(cpu, 'tdp_w', 65) if cpu else 0
    gpu_tdp = _spec(gpu, 'tdp_w', 0) if gpu else 0
    return int((cpu_tdp + gpu_tdp + 70) * 1.3)


def validar_compatibilidad(productos):
    productos = list(productos)
    errores = []
    advertencias = []

    if productos and all(tipo_componente(producto) is None for producto in productos):
        return {
            'compatible': True,
            'errores': [],
            'advertencias': [
                'Equipo completo: la disponibilidad final se verifica con un asesor.'
            ],
            'consumo_estimado_w': 0,
        }

    por_tipo = defaultdict(list)
    for producto in productos:
        tipo = tipo_componente(producto)
        if tipo:
            por_tipo[tipo].append(producto)

    for tipo in ('cpu', 'motherboard', 'ram', 'storage', 'gpu', 'psu', 'case'):
        if len(por_tipo[tipo]) > 1:
            errores.append(
                f'Se recibió más de un componente de tipo {tipo}.'
            )

    cpu = por_tipo['cpu'][0] if por_tipo['cpu'] else None
    motherboard = por_tipo['motherboard'][0] if por_tipo['motherboard'] else None
    rams = por_tipo['ram']
    storage = por_tipo['storage'][0] if por_tipo['storage'] else None
    gpu = por_tipo['gpu'][0] if por_tipo['gpu'] else None
    psu = por_tipo['psu'][0] if por_tipo['psu'] else None
    case = por_tipo['case'][0] if por_tipo['case'] else None
    cooler = por_tipo['cooler'][0] if por_tipo['cooler'] else None

    if cpu is None:
        advertencias.append(
            'No se recibió un procesador; no se puede verificar el socket.'
        )

    if cpu and not gpu and not _spec(cpu, 'graficos_integrados'):
        errores.append(
            'La CPU no tiene gráficos integrados y no se recibió una GPU.'
        )

    if cpu and motherboard:
        socket_cpu = _spec(cpu, 'socket')
        socket_mobo = _spec(motherboard, 'socket')
        if socket_cpu and socket_mobo and socket_cpu != socket_mobo:
            errores.append(
                f'Socket incompatible: CPU {socket_cpu} y placa {socket_mobo}.'
            )
        elif not socket_cpu or not socket_mobo:
            advertencias.append(
                'Falta el socket de la CPU o de la tarjeta madre; '
                'no se pudo verificar.'
            )

    if motherboard:
        ram_types_mobo = set(_spec(motherboard, 'ram_types', []) or [])
        for memoria in rams:
            ram_type = _spec(memoria, 'ram_type')
            if ram_type and ram_types_mobo and ram_type not in ram_types_mobo:
                errores.append(
                    f'RAM incompatible: {ram_type} no es aceptada por '
                    f'{motherboard.nombre_producto}.'
                )
            elif not ram_type:
                advertencias.append(
                    f'La memoria {memoria.nombre_producto} no especifica tipo DDR.'
                )
        if cpu and rams:
            cpu_ram_types = set(_spec(cpu, 'ram_types', []) or [])
            for memoria in rams:
                ram_type = _spec(memoria, 'ram_type')
                if ram_type and cpu_ram_types and ram_type not in cpu_ram_types:
                    errores.append(
                        f'La CPU no admite memoria {ram_type}.'
                    )
        elif not rams:
            advertencias.append('No se recibió memoria RAM.')

    if gpu and motherboard:
        pcie_gpu = _normalizar_version(_spec(gpu, 'pcie_version'))
        pcie_mobo = _normalizar_version(_spec(motherboard, 'pcie_version'))
        if pcie_gpu and pcie_mobo and pcie_gpu > pcie_mobo:
            advertencias.append(
                'La GPU es PCIe más reciente que la placa; funcionará '
                'a la velocidad de la ranura.'
            )
        elif pcie_gpu is None or pcie_mobo is None:
            advertencias.append(
                'No se pudo verificar la versión PCIe de la GPU o la placa.'
            )

    if gpu and case:
        largo_gpu = _spec(gpu, 'largo_mm')
        largo_max = _spec(case, 'largo_gpu_max_mm')
        if largo_gpu and largo_max and largo_gpu > largo_max:
            errores.append(
                f'La GPU mide {largo_gpu} mm y el gabinete admite '
                f'hasta {largo_max} mm.'
            )
        elif not largo_gpu or not largo_max:
            advertencias.append(
                'No se pudo verificar el largo de la GPU en el gabinete.'
            )

    if motherboard and case:
        form_factor = _spec(motherboard, 'form_factor')
        formatos = set(_spec(case, 'form_factors', []) or [])
        if form_factor and formatos and form_factor not in formatos:
            errores.append(
                f'El gabinete no soporta el formato {form_factor}.'
            )
        elif not form_factor or not formatos:
            advertencias.append(
                'No se pudo verificar el formato de la tarjeta madre '
                'en el gabinete.'
            )

    if psu:
        consumo = _consumo_estimado(cpu, gpu)
        fuente_gpu = _spec(gpu, 'fuente_recomendada_w', 0) if gpu else 0
        requerido = max(consumo, fuente_gpu)
        vatios = _spec(psu, 'vatios', 0)
        if vatios and requerido > vatios:
            errores.append(
                f'La fuente de {vatios} W no cubre el consumo estimado '
                f'de {requerido} W.'
            )
        elif not vatios:
            advertencias.append('La fuente no especifica vataje.')
    else:
        advertencias.append('No se recibió fuente de poder.')

    if cooler and cpu:
        sockets = set(_spec(cooler, 'sockets', []) or [])
        socket_cpu = _spec(cpu, 'socket')
        if sockets and socket_cpu and socket_cpu not in sockets:
            errores.append(
                f'El refrigerador no soporta el socket {socket_cpu}.'
            )
        tdp_cpu = _spec(cpu, 'tdp_w', 0)
        tdp_cooler = _spec(cooler, 'tdp_soportado_w', 0)
        if tdp_cpu and tdp_cooler and tdp_cooler < tdp_cpu:
            errores.append(
                'El refrigerador no cubre el TDP del procesador.'
            )

    if cpu and not gpu and _spec(cpu, 'graficos_integrados'):
        if motherboard:
            salidas = _spec(motherboard, 'video_outputs', []) or []
            if not salidas:
                advertencias.append(
                    'La CPU usa gráficos integrados, pero la placa no '
                    'especifica salidas de video.'
                )

    if cpu and motherboard:
        chipset = str(_spec(motherboard, 'chipset', '')).upper()
        socket = str(_spec(cpu, 'socket', '')).upper()
        if chipset in ('B550', 'A520') and socket == 'AM4':
            advertencias.append(
                'Puede requerirse actualización de BIOS para Ryzen 5000.'
            )
        if chipset == 'B760' and socket == 'LGA1700':
            advertencias.append(
                'Puede requerirse actualización de BIOS para Intel 13.ª/14.ª.'
            )
        if chipset == 'B650' and socket == 'AM5':
            advertencias.append(
                'Verificar versión de BIOS para procesadores Ryzen recientes.'
            )

    if storage and motherboard:
        interfaz = _spec(storage, 'interfaz')
        if interfaz == 'NVMe' and not _spec(motherboard, 'm2_slots'):
            errores.append(
                'La placa no tiene ranuras M.2 para el SSD NVMe.'
            )
        if interfaz == 'SATA' and not _spec(motherboard, 'sata_ports'):
            errores.append(
                'La placa no tiene puertos SATA para el SSD SATA.'
            )

    return {
        'compatible': not errores,
        'errores': errores,
        'advertencias': advertencias,
        'consumo_estimado_w': _consumo_estimado(cpu, gpu),
    }


def productos_por_id(ids):
    return list(Producto.objects.filter(id_producto__in=ids).select_related('categoria'))
