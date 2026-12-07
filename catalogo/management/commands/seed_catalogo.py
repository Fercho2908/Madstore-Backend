from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction

from catalogo.models import Categoria, Producto


CATEGORIAS = {
    'Procesadores': 'Procesadores AMD e Intel para equipos de escritorio.',
    'Tarjetas Madre': 'Placas base para plataformas AM4, AM5 y LGA1700.',
    'Tarjetas Gráficas': 'Tarjetas gráficas dedicadas para gaming y creación.',
    'Memoria RAM': 'Módulos y kits DDR4 y DDR5.',
    'Almacenamiento': 'Unidades SSD NVMe y SATA.',
    'Fuentes de Poder': 'Fuentes certificadas para configuraciones de escritorio.',
    'Gabinetes': 'Gabinetes ATX y Micro-ATX.',
    'Refrigeración': 'Soluciones de refrigeración para procesadores.',
}


DESTACADOS = {
    'AMD Ryzen 5 5600G',
    'NVIDIA GeForce RTX 4060 8 GB',
    'DDR5 32 GB (2 x 16 GB) 6000 MHz',
    'SSD NVMe 1 TB Gen4',
}


def resumen_de(datos):
    specs = datos['especificaciones']
    tipo = specs.get('tipo_componente')
    nombre = datos['nombre_producto']

    if tipo == 'cpu':
        return (
            f"Procesador de {specs['nucleos']} núcleos y {specs['hilos']} "
            f"hilos para socket {specs['socket']}."
        )
    if tipo == 'motherboard':
        return (
            f"Placa base {specs['form_factor']} para socket "
            f"{specs['socket']} con soporte {', '.join(specs['ram_types'])}."
        )
    if tipo == 'gpu':
        return (
            f"Tarjeta gráfica PCIe {specs['pcie_version']} con "
            f"{specs['tdp_w']} W de consumo y fuente recomendada de "
            f"{specs['fuente_recomendada_w']} W."
        )
    if tipo == 'ram':
        return (
            f"Memoria {specs['ram_type']} de {specs['capacidad_gb']} GB "
            f"en {specs['modulos']} módulo(s) a "
            f"{specs['frecuencia_mhz']} MHz."
        )
    if tipo == 'storage':
        return (
            f"Almacenamiento {specs['interfaz']} de "
            f"{specs['capacidad_gb']} GB en formato "
            f"{specs['form_factor']}."
        )
    if tipo == 'psu':
        return (
            f"Fuente de {specs['vatios']} W con certificación "
            f"{specs['certificacion']}."
        )
    if tipo == 'case':
        return (
            f"Gabinete compatible con {', '.join(specs['form_factors'])}, "
            f"GPU de hasta {specs['largo_gpu_max_mm']} mm y cooler de "
            f"{specs['altura_cooler_max_mm']} mm."
        )
    if tipo == 'cooler':
        return (
            f"Refrigeración {specs.get('tipo', 'para CPU')} compatible con "
            f"{', '.join(specs.get('sockets', []))}."
        )
    return f"{nombre} con especificaciones verificadas por la tienda."


def cpu(nombre, categoria, precio, stock, socket, nucleos, hilos, tdp,
        ram_types, pcie, igpu, rendimiento, usos):
    return {
        'nombre_producto': nombre,
        'categoria': categoria,
        'precio_usd': Decimal(precio),
        'stock_fisico': stock,
        'disponible': True,
        'especificaciones': {
            'tipo_componente': 'cpu',
            'socket': socket,
            'nucleos': nucleos,
            'hilos': hilos,
            'tdp_w': tdp,
            'ram_types': ram_types,
            'pcie_version': pcie,
            'graficos_integrados': igpu,
            'rendimiento': rendimiento,
            'usos': usos,
        },
    }


def motherboard(nombre, precio, stock, socket, ram_types, form_factor,
                pcie, m2_slots, sata_ports, video_outputs,
                wifi=False, chipset=''):
    return {
        'nombre_producto': nombre,
        'categoria': 'Tarjetas Madre',
        'precio_usd': Decimal(precio),
        'stock_fisico': stock,
        'disponible': True,
        'especificaciones': {
            'tipo_componente': 'motherboard',
            'socket': socket,
            'ram_types': ram_types,
            'form_factor': form_factor,
            'pcie_version': pcie,
            'm2_slots': m2_slots,
            'sata_ports': sata_ports,
            'video_outputs': video_outputs,
            'wifi': wifi,
            'chipset': chipset,
        },
    }


def gpu(nombre, precio, stock, pcie, tdp, fuente, largo, rendimiento):
    return {
        'nombre_producto': nombre,
        'categoria': 'Tarjetas Gráficas',
        'precio_usd': Decimal(precio),
        'stock_fisico': stock,
        'disponible': True,
        'especificaciones': {
            'tipo_componente': 'gpu',
            'pcie_version': pcie,
            'tdp_w': tdp,
            'fuente_recomendada_w': fuente,
            'largo_mm': largo,
            'rendimiento': rendimiento,
        },
    }


def ram(nombre, precio, stock, tipo, capacidad, modulos, frecuencia):
    return {
        'nombre_producto': nombre,
        'categoria': 'Memoria RAM',
        'precio_usd': Decimal(precio),
        'stock_fisico': stock,
        'disponible': True,
        'especificaciones': {
            'tipo_componente': 'ram',
            'ram_type': tipo,
            'capacidad_gb': capacidad,
            'modulos': modulos,
            'frecuencia_mhz': frecuencia,
        },
    }


def storage(nombre, precio, stock, interfaz, pcie, capacidad, form_factor):
    return {
        'nombre_producto': nombre,
        'categoria': 'Almacenamiento',
        'precio_usd': Decimal(precio),
        'stock_fisico': stock,
        'disponible': True,
        'especificaciones': {
            'tipo_componente': 'storage',
            'interfaz': interfaz,
            'pcie_version': pcie,
            'capacidad_gb': capacidad,
            'form_factor': form_factor,
        },
    }


def psu(nombre, precio, stock, vatios, certificacion, eficiencia, conectores):
    return {
        'nombre_producto': nombre,
        'categoria': 'Fuentes de Poder',
        'precio_usd': Decimal(precio),
        'stock_fisico': stock,
        'disponible': True,
        'especificaciones': {
            'tipo_componente': 'psu',
            'vatios': vatios,
            'certificacion': certificacion,
            'eficiencia': eficiencia,
            'conectores_pcie': conectores,
        },
    }


def case(nombre, precio, stock, form_factors, largo_gpu, altura_cooler):
    return {
        'nombre_producto': nombre,
        'categoria': 'Gabinetes',
        'precio_usd': Decimal(precio),
        'stock_fisico': stock,
        'disponible': True,
        'especificaciones': {
            'tipo_componente': 'case',
            'form_factors': form_factors,
            'largo_gpu_max_mm': largo_gpu,
            'altura_cooler_max_mm': altura_cooler,
        },
    }


PRODUCTOS = [
    cpu(
        'AMD Ryzen 5 5600G', 'Procesadores', '135.00', 8,
        'AM4', 6, 12, 65, ['DDR4'], '3.0', True,
        {'gaming_1080p': 55, 'gaming_1440p': 30, 'productividad': 65, 'creacion': 50},
        ['oficina', 'hogar', 'gaming', 'estudios'],
    ),
    cpu(
        'AMD Ryzen 5 5600', 'Procesadores', '125.00', 10,
        'AM4', 6, 12, 65, ['DDR4'], '4.0', False,
        {'gaming_1080p': 70, 'gaming_1440p': 45, 'productividad': 65, 'creacion': 50},
        ['gaming', 'oficina', 'desarrollo'],
    ),
    cpu(
        'AMD Ryzen 7 5700X', 'Procesadores', '180.00', 6,
        'AM4', 8, 16, 65, ['DDR4'], '4.0', False,
        {'gaming_1080p': 80, 'gaming_1440p': 60, 'productividad': 75, 'creacion': 75},
        ['gaming', 'diseno', 'streaming', 'desarrollo'],
    ),
    cpu(
        'AMD Ryzen 5 7600', 'Procesadores', '220.00', 5,
        'AM5', 6, 12, 65, ['DDR5'], '5.0', True,
        {'gaming_1080p': 75, 'gaming_1440p': 55, 'productividad': 75, 'creacion': 65},
        ['gaming', 'oficina', 'desarrollo'],
    ),
    cpu(
        'AMD Ryzen 7 7700', 'Procesadores', '320.00', 4,
        'AM5', 8, 16, 65, ['DDR5'], '5.0', True,
        {'gaming_1080p': 85, 'gaming_1440p': 70, 'productividad': 85, 'creacion': 85},
        ['gaming', 'diseno', 'streaming', 'desarrollo'],
    ),
    cpu(
        'Intel Core i5-12400F', 'Procesadores', '130.00', 8,
        'LGA1700', 6, 12, 65, ['DDR4', 'DDR5'], '5.0', False,
        {'gaming_1080p': 72, 'gaming_1440p': 48, 'productividad': 70, 'creacion': 55},
        ['gaming', 'oficina', 'estudios'],
    ),
    cpu(
        'Intel Core i5-13400F', 'Procesadores', '175.00', 7,
        'LGA1700', 10, 16, 65, ['DDR4', 'DDR5'], '5.0', False,
        {'gaming_1080p': 78, 'gaming_1440p': 55, 'productividad': 78, 'creacion': 65},
        ['gaming', 'streaming', 'desarrollo'],
    ),
    cpu(
        'Intel Core i7-12700F', 'Procesadores', '260.00', 5,
        'LGA1700', 12, 20, 65, ['DDR4', 'DDR5'], '5.0', False,
        {'gaming_1080p': 82, 'gaming_1440p': 62, 'productividad': 85, 'creacion': 80},
        ['gaming', 'diseno', 'streaming', 'desarrollo'],
    ),
    motherboard(
        'Placa AM4 B550', '95.00', 10, 'AM4', ['DDR4'], 'ATX',
        '4.0', 2, 4, ['HDMI', 'DisplayPort'], chipset='B550',
    ),
    motherboard(
        'Placa AM4 A520', '70.00', 8, 'AM4', ['DDR4'], 'Micro-ATX',
        '3.0', 1, 4, ['HDMI'], chipset='A520',
    ),
    motherboard(
        'Placa AM5 B650', '150.00', 6, 'AM5', ['DDR5'], 'ATX',
        '5.0', 2, 4, ['HDMI', 'DisplayPort'], chipset='B650',
    ),
    motherboard(
        'Placa LGA1700 B760 DDR4', '120.00', 6, 'LGA1700', ['DDR4'], 'ATX',
        '4.0', 2, 4, ['HDMI', 'DisplayPort'], chipset='B760',
    ),
    motherboard(
        'Placa LGA1700 B760 DDR5', '130.00', 5, 'LGA1700', ['DDR5'], 'ATX',
        '4.0', 2, 4, ['HDMI', 'DisplayPort'], chipset='B760',
    ),
    motherboard(
        'Placa LGA1700 H610 DDR4', '85.00', 8, 'LGA1700', ['DDR4'], 'Micro-ATX',
        '4.0', 1, 4, ['HDMI'], chipset='H610',
    ),
    gpu(
        'AMD Radeon RX 6600 8 GB', '210.00', 6, '4.0', 132, 500, 200,
        {'gaming_1080p': 65, 'gaming_1440p': 40, 'creacion': 45},
    ),
    gpu(
        'NVIDIA GeForce RTX 3060 12 GB', '280.00', 5, '4.0', 170, 550, 242,
        {'gaming_1080p': 75, 'gaming_1440p': 50, 'creacion': 55},
    ),
    gpu(
        'NVIDIA GeForce RTX 4060 8 GB', '310.00', 5, '4.0', 115, 550, 200,
        {'gaming_1080p': 78, 'gaming_1440p': 52, 'creacion': 55},
    ),
    gpu(
        'NVIDIA GeForce RTX 4070 12 GB', '540.00', 3, '4.0', 200, 650, 244,
        {'gaming_1080p': 92, 'gaming_1440p': 75, 'creacion': 80},
    ),
    ram('DDR4 8 GB 3200 MHz', '22.00', 15, 'DDR4', 8, 1, 3200),
    ram('DDR4 16 GB (2 x 8 GB) 3200 MHz', '42.00', 12, 'DDR4', 16, 2, 3200),
    ram('DDR4 32 GB (2 x 16 GB) 3600 MHz', '80.00', 8, 'DDR4', 32, 2, 3600),
    ram('DDR5 16 GB (2 x 8 GB) 5600 MHz', '65.00', 8, 'DDR5', 16, 2, 5600),
    ram('DDR5 32 GB (2 x 16 GB) 6000 MHz', '115.00', 6, 'DDR5', 32, 2, 6000),
    storage('SSD NVMe 500 GB Gen3', '38.00', 12, 'NVMe', '3.0', 500, 'M.2'),
    storage('SSD NVMe 1 TB Gen4', '70.00', 10, 'NVMe', '4.0', 1000, 'M.2'),
    storage('SSD SATA 480 GB', '32.00', 8, 'SATA', None, 480, '2.5'),
    psu('Fuente 550 W 80 Plus Bronze', '48.00', 10, 550, '80 Plus Bronze', 0.85, 2),
    psu('Fuente 650 W 80 Plus Bronze', '62.00', 8, 650, '80 Plus Bronze', 0.85, 3),
    psu('Fuente 750 W 80 Plus Gold', '95.00', 5, 750, '80 Plus Gold', 0.90, 4),
    case(
        'Gabinete ATX con panel lateral y buen flujo de aire',
        '55.00', 8, ['ATX', 'Micro-ATX', 'Mini-ITX'], 330, 160,
    ),
    case(
        'Gabinete Micro-ATX compacto',
        '40.00', 10, ['Micro-ATX', 'Mini-ITX'], 300, 155,
    ),
    {
        'nombre_producto': 'Refrigeración líquida AIO 240 mm',
        'categoria': 'Refrigeración',
        'precio_usd': Decimal('85.00'),
        'stock_fisico': 5,
        'disponible': True,
        'especificaciones': {
            'tipo_componente': 'cooler',
            'tipo': 'AIO',
            'sockets': ['AM4', 'AM5', 'LGA1700'],
            'tdp_soportado_w': 250,
        },
    },
]


class Command(BaseCommand):
    help = 'Carga categorías y productos base con especificaciones normalizadas.'

    @transaction.atomic
    def handle(self, *args, **options):
        categorias = {}
        for orden, (nombre, descripcion) in enumerate(CATEGORIAS.items()):
            categoria, _ = Categoria.objects.get_or_create(
                nombre=nombre,
                defaults={'descripcion': descripcion, 'orden': orden},
            )
            actualizado = False
            if not categoria.descripcion:
                categoria.descripcion = descripcion
                actualizado = True
            if categoria.orden != orden:
                categoria.orden = orden
                actualizado = True
            if actualizado:
                categoria.save()
            categorias[nombre] = categoria

        creados = 0
        actualizados = 0
        for datos in PRODUCTOS:
            categoria = categorias[datos['categoria']]
            nombre = datos['nombre_producto']
            defaults = {
                'resumen': datos.get('resumen') or resumen_de(datos),
                'destacado': nombre in DESTACADOS,
                'precio_usd': datos['precio_usd'],
                'stock_fisico': datos['stock_fisico'],
                'disponible': datos['disponible'],
                'especificaciones': datos['especificaciones'],
            }
            _, creado = Producto.objects.update_or_create(
                nombre_producto=datos['nombre_producto'],
                categoria=categoria,
                defaults=defaults,
            )
            if creado:
                creados += 1
            else:
                actualizados += 1

        self.stdout.write(self.style.SUCCESS(
            f'Catálogo cargado: {creados} productos creados, '
            f'{actualizados} actualizados, {len(categorias)} categorías.'
        ))
