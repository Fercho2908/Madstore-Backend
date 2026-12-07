from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction

from catalogo.models import Categoria, Producto


CATEGORIAS = {
    'Laptops': 'Laptops para estudio, trabajo, productividad y gaming.',
    'PC de Escritorio': 'Equipos de escritorio armados y listos para usar.',
}


def laptop(nombre, precio, stock, resumen, cpu, gpu, ram, almacenamiento,
           pantalla, sistema_operativo, destacado=False):
    return {
        'nombre_producto': nombre,
        'categoria': 'Laptops',
        'precio_usd': Decimal(precio),
        'stock_fisico': stock,
        'disponible': True,
        'resumen': resumen,
        'destacado': destacado,
        'especificaciones': {
            'tipo_componente': 'equipo',
            'tipo_equipo': 'laptop',
            'cpu': cpu,
            'gpu': gpu,
            'ram': ram,
            'almacenamiento': almacenamiento,
            'pantalla': pantalla,
            'sistema_operativo': sistema_operativo,
            'garantia_meses': 12,
        },
    }


def escritorio(nombre, precio, stock, resumen, cpu, gpu, ram, almacenamiento,
               fuente_w, sistema_operativo, destacado=False):
    return {
        'nombre_producto': nombre,
        'categoria': 'PC de Escritorio',
        'precio_usd': Decimal(precio),
        'stock_fisico': stock,
        'disponible': True,
        'resumen': resumen,
        'destacado': destacado,
        'especificaciones': {
            'tipo_componente': 'equipo',
            'tipo_equipo': 'escritorio',
            'cpu': cpu,
            'gpu': gpu,
            'ram': ram,
            'almacenamiento': almacenamiento,
            'fuente_w': fuente_w,
            'sistema_operativo': sistema_operativo,
            'garantia_meses': 12,
        },
    }


COMPUTADORAS = [
    laptop(
        'Lenovo IdeaPad 1 14"', '279.00', 6,
        'Laptop de entrada para estudio, ofimática y navegación.',
        'Intel Celeron N4020', 'Intel UHD Graphics 600',
        '8 GB DDR4', '256 GB SSD',
        '14" HD', 'Windows 11 Home',
    ),
    laptop(
        'HP 250 G9 15.6"', '399.00', 5,
        'Laptop equilibrada para trabajo de oficina y clases.',
        'Intel Core i3-1215U', 'Intel UHD Graphics',
        '8 GB DDR4', '512 GB SSD',
        '15.6" Full HD', 'Windows 11 Home',
    ),
    laptop(
        'ASUS Vivobook 15', '499.00', 5,
        'Laptop versátil para productividad y multitarea diaria.',
        'AMD Ryzen 5 7520U', 'AMD Radeon 610M',
        '8 GB LPDDR5', '512 GB SSD',
        '15.6" Full HD', 'Windows 11 Home', destacado=True,
    ),
    laptop(
        'Acer Aspire 5 15.6"', '599.00', 4,
        'Laptop de gama media para estudio y trabajo exigente.',
        'Intel Core i5-1235U', 'Intel Iris Xe Graphics',
        '16 GB DDR4', '512 GB SSD',
        '15.6" Full HD', 'Windows 11 Home',
    ),
    laptop(
        'Lenovo ThinkPad E14 Gen 5', '749.00', 3,
        'Laptop profesional con teclado cómodo y seguridad empresarial.',
        'AMD Ryzen 7 7730U', 'AMD Radeon Graphics',
        '16 GB DDR4', '512 GB SSD',
        '14" WUXGA', 'Windows 11 Pro',
    ),
    laptop(
        'ASUS TUF Gaming F15', '949.00', 3,
        'Laptop gaming con pantalla rápida y gráficos dedicados.',
        'Intel Core i5-12500H', 'NVIDIA GeForce RTX 3050 4 GB',
        '16 GB DDR4', '512 GB SSD',
        '15.6" Full HD 144 Hz', 'Windows 11 Home', destacado=True,
    ),
    escritorio(
        'PC Escritorio Oficina Compacta', '249.00', 8,
        'Equipo compacto para ofimática, navegación y tareas básicas.',
        'AMD Athlon 3000G', 'AMD Radeon Vega 3',
        '8 GB DDR4', '240 GB SSD',
        450, 'Windows 11 Home',
    ),
    escritorio(
        'PC Escritorio Estudio AMD', '399.00', 6,
        'Equipo para estudio y hogar con gráficos integrados.',
        'AMD Ryzen 5 5600G', 'AMD Radeon Vega 7',
        '8 GB DDR4', '500 GB SSD NVMe',
        550, 'Windows 11 Home',
    ),
    escritorio(
        'PC Escritorio Productividad Pro', '549.00', 5,
        'Equipo para trabajo profesional con 16 GB de RAM y 1 TB.',
        'AMD Ryzen 5 5600G', 'AMD Radeon Vega 7',
        '16 GB DDR4', '1 TB SSD NVMe',
        650, 'Windows 11 Pro', destacado=True,
    ),
    escritorio(
        'PC Gamer Inicial RX 6600', '699.00', 4,
        'PC gamer para 1080p con gráficos dedicados y 1 TB NVMe.',
        'AMD Ryzen 5 5600', 'AMD Radeon RX 6600 8 GB',
        '16 GB DDR4', '1 TB SSD NVMe',
        650, 'Windows 11 Home',
    ),
    escritorio(
        'PC Workstation Diseño RTX 3060', '899.00', 3,
        'Equipo para diseño, edición y creación de contenido.',
        'AMD Ryzen 7 5700X', 'NVIDIA GeForce RTX 3060 12 GB',
        '32 GB DDR4', '1 TB SSD NVMe',
        750, 'Windows 11 Pro',
    ),
    escritorio(
        'PC Gamer RTX 4060', '999.00', 3,
        'PC gamer de gama media para 1080p y 1440p.',
        'AMD Ryzen 5 5600', 'NVIDIA GeForce RTX 4060 8 GB',
        '16 GB DDR4', '1 TB SSD NVMe',
        750, 'Windows 11 Home', destacado=True,
    ),
]


class Command(BaseCommand):
    help = 'Carga laptops y PC de escritorio completas en el inventario.'

    @transaction.atomic
    def handle(self, *args, **options):
        categorias = {}
        for orden, (nombre, descripcion) in enumerate(CATEGORIAS.items(), start=8):
            categoria, _ = Categoria.objects.get_or_create(
                nombre=nombre,
                defaults={'descripcion': descripcion, 'orden': orden},
            )
            categorias[nombre] = categoria

        creados = 0
        actualizados = 0
        for datos in COMPUTADORAS:
            categoria = categorias[datos['categoria']]
            _, creado = Producto.objects.update_or_create(
                nombre_producto=datos['nombre_producto'],
                categoria=categoria,
                defaults={
                    'resumen': datos['resumen'],
                    'destacado': datos['destacado'],
                    'precio_usd': datos['precio_usd'],
                    'stock_fisico': datos['stock_fisico'],
                    'disponible': datos['disponible'],
                    'especificaciones': datos['especificaciones'],
                },
            )
            if creado:
                creados += 1
            else:
                actualizados += 1

        self.stdout.write(self.style.SUCCESS(
            f'Computadoras cargadas: {creados} creadas, '
            f'{actualizados} actualizadas, {len(categorias)} categorías.'
        ))
