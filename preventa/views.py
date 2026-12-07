from uuid import UUID

from django.db.models import ProtectedError
from django.utils.dateparse import parse_date
from rest_framework import filters, mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from usuarios.permissions import (
    EsAdministrador,
    EsPersonalInterno,
    EsPropietarioOStaff,
)
from usuarios.roles import Rol, rol_de

from .models import Cliente, Cotizacion, InteraccionPreventa
from .serializers import (
    ClienteSerializer,
    CompatibilidadRequestSerializer,
    CotizacionCreateSerializer,
    CotizacionSerializer,
    InteraccionPreventaSerializer,
    MotivoReversionSerializer,
    RecomendacionRequestSerializer,
)
from .services.compatibilidad import (
    productos_por_id,
    validar_compatibilidad,
)
from .services.cotizaciones import (
    CotizacionError,
    cancelar_cotizacion,
    convertir_cotizacion,
    crear_cotizacion,
    revertir_cotizacion,
)
from .services.recomendaciones import (
    RecomendacionError,
    recomendar,
    resultado_a_respuesta,
)
from .services.whatsapp import whatsapp_url


def _cliente_del_usuario(user):
    return getattr(user, 'cliente', None)


def _resolver_cliente(request, cliente_id=None):
    if rol_de(request.user) in Rol.INTERNOS:
        if not cliente_id:
            raise ValidationError({'cliente_id': 'Este campo es obligatorio.'})
        try:
            return Cliente.objects.get(pk=cliente_id)
        except Cliente.DoesNotExist as exc:
            raise ValidationError({'cliente_id': 'El cliente no existe.'}) from exc

    cliente = _cliente_del_usuario(request.user)
    if cliente is None:
        raise PermissionDenied(
            'El usuario no tiene un perfil de cliente vinculado.'
        )
    return cliente


class ClienteViewSet(viewsets.ModelViewSet):
    serializer_class = ClienteSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = (filters.SearchFilter, filters.OrderingFilter)
    search_fields = (
        'nombre',
        'telefono',
        'usuario__username',
        'usuario__email',
    )
    ordering_fields = ('nombre', 'fecha_registro')
    ordering = ('-fecha_registro',)

    def get_queryset(self):
        if rol_de(self.request.user) in Rol.INTERNOS:
            return Cliente.objects.select_related('usuario').all()
        return Cliente.objects.filter(usuario=self.request.user)

    def get_permissions(self):
        if self.action in ('list', 'retrieve'):
            return [IsAuthenticated(), EsPropietarioOStaff()]
        if self.action == 'destroy':
            return [EsAdministrador()]
        if self.action in ('create', 'update', 'partial_update'):
            return [EsPersonalInterno()]
        return [IsAuthenticated()]

    def destroy(self, request, *args, **kwargs):
        try:
            return super().destroy(request, *args, **kwargs)
        except ProtectedError:
            return Response(
                {
                    'detail': (
                        'El cliente tiene cotizaciones asociadas y no puede '
                        'eliminarse.'
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )


class InteraccionPreventaViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = InteraccionPreventaSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = (filters.SearchFilter, filters.OrderingFilter)
    search_fields = ('pregunta_usuario', 'respuesta_ia', 'cliente__nombre')
    ordering_fields = ('fecha_hora', 'numero_pregunta')
    ordering = ('-fecha_hora',)

    def get_queryset(self):
        queryset = InteraccionPreventa.objects.select_related('cliente')
        if rol_de(self.request.user) not in Rol.INTERNOS:
            cliente = _cliente_del_usuario(self.request.user)
            if cliente is None:
                return queryset.none()
            queryset = queryset.filter(cliente=cliente)

        cliente_id = self.request.query_params.get('cliente_id')
        if cliente_id and rol_de(self.request.user) in Rol.INTERNOS:
            if not cliente_id.isdigit():
                raise ValidationError(
                    {'cliente_id': 'Debe ser un identificador numérico.'}
                )
            queryset = queryset.filter(cliente_id=int(cliente_id))

        sesion_id = self.request.query_params.get('sesion_id')
        if sesion_id:
            try:
                queryset = queryset.filter(sesion_id=UUID(sesion_id))
            except ValueError as exc:
                raise ValidationError({
                    'sesion_id': 'El identificador de sesión no es válido.'
                }) from exc

        return queryset


class CotizacionViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = CotizacionSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = (filters.SearchFilter, filters.OrderingFilter)
    search_fields = (
        'cliente__nombre',
        'cliente__telefono',
        'interaccion__pregunta_usuario',
    )
    ordering_fields = ('fecha_creacion', 'monto_total_usd', 'estado')
    ordering = ('-fecha_creacion',)

    def get_queryset(self):
        queryset = (
            Cotizacion.objects.select_related(
                'cliente',
                'interaccion',
                'convertida_por',
                'revertida_por',
            )
            .prefetch_related('detalles__producto')
        )
        if rol_de(self.request.user) in Rol.INTERNOS:
            params = self.request.query_params
            cliente_id = params.get('cliente_id')
            if cliente_id:
                if not cliente_id.isdigit():
                    raise ValidationError(
                        {'cliente_id': 'Debe ser un identificador numérico.'}
                    )
                queryset = queryset.filter(cliente_id=int(cliente_id))
            estado = params.get('estado')
            if estado:
                queryset = queryset.filter(estado=estado)
            fecha_desde = parse_date(params.get('fecha_desde', ''))
            if fecha_desde:
                queryset = queryset.filter(
                    fecha_creacion__date__gte=fecha_desde
                )
            fecha_hasta = parse_date(params.get('fecha_hasta', ''))
            if fecha_hasta:
                queryset = queryset.filter(
                    fecha_creacion__date__lte=fecha_hasta
                )
            return queryset
        cliente = _cliente_del_usuario(self.request.user)
        if cliente is None:
            return queryset.none()
        return queryset.filter(cliente=cliente)

    def get_permissions(self):
        if self.action == 'convertir':
            return [EsPersonalInterno()]
        if self.action == 'revertir':
            return [EsAdministrador()]
        if self.action == 'cancelar':
            return [IsAuthenticated(), EsPropietarioOStaff()]
        return [IsAuthenticated()]

    def get_serializer_class(self):
        if self.action == 'create':
            return CotizacionCreateSerializer
        if self.action == 'revertir':
            return MotivoReversionSerializer
        return CotizacionSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        cliente = _resolver_cliente(request, data.get('cliente_id'))

        interaccion = None
        interaccion_id = data.get('interaccion')
        if interaccion_id:
            try:
                interaccion = InteraccionPreventa.objects.get(pk=interaccion_id)
            except InteraccionPreventa.DoesNotExist as exc:
                raise ValidationError(
                    {'interaccion': 'La interacción no existe.'}
                ) from exc
            if interaccion.cliente_id != cliente.id_cliente:
                raise ValidationError({
                    'interaccion': 'La interacción no pertenece al cliente.'
                })

        try:
            cotizacion = crear_cotizacion(
                cliente=cliente,
                uso_pretendido=data['uso_pretendido'],
                items=data['items'],
                interaccion=interaccion,
                presupuesto_max_usd=data.get('presupuesto_max_usd'),
                notas=data.get('notas', ''),
            )
        except CotizacionError as exc:
            raise ValidationError(exc.detalles or exc.mensaje) from exc

        output = CotizacionSerializer(cotizacion, context={'request': request})
        return Response(output.data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'], permission_classes=[EsPersonalInterno])
    def convertir(self, request, pk=None):
        cotizacion = self.get_object()
        try:
            cotizacion = convertir_cotizacion(cotizacion, request.user)
        except CotizacionError as exc:
            raise ValidationError(exc.mensaje) from exc
        return Response(CotizacionSerializer(cotizacion).data)

    @action(detail=True, methods=['post'], permission_classes=[EsAdministrador])
    def revertir(self, request, pk=None):
        cotizacion = self.get_object()
        serializer = MotivoReversionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            cotizacion = revertir_cotizacion(
                cotizacion,
                request.user,
                serializer.validated_data['motivo_reversion'],
            )
        except CotizacionError as exc:
            raise ValidationError(exc.mensaje) from exc
        return Response(CotizacionSerializer(cotizacion).data)

    @action(detail=True, methods=['post'])
    def cancelar(self, request, pk=None):
        cotizacion = self.get_object()
        try:
            cotizacion = cancelar_cotizacion(cotizacion, request.user)
        except CotizacionError as exc:
            raise ValidationError(exc.mensaje) from exc
        return Response(
            CotizacionSerializer(cotizacion, context={'request': request}).data
        )

    @action(detail=True, methods=['get'], permission_classes=[IsAuthenticated])
    def whatsapp(self, request, pk=None):
        cotizacion = self.get_object()
        return Response({'whatsapp_url': whatsapp_url(cotizacion)})


class CompatibilidadView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = CompatibilidadRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        ids = serializer.validated_data['productos']
        productos = productos_por_id(ids)
        if len(productos) != len(set(ids)):
            encontrados = {p.id_producto for p in productos}
            faltantes = sorted(set(ids) - encontrados)
            raise ValidationError({
                'productos': f'No existen los productos: {faltantes}'
            })
        resultado = validar_compatibilidad(productos)
        resultado['productos'] = [
            {
                'producto_id': producto.id_producto,
                'nombre': producto.nombre_producto,
                'tipo': producto.especificaciones.get('tipo_componente', ''),
            }
            for producto in productos
        ]
        return Response(resultado)


class RecomendacionView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_scope = 'recommendation'

    def post(self, request):
        serializer = RecomendacionRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        try:
            resultado = recomendar(
                uso_pretendido=data['uso_pretendido'],
                presupuesto_max_usd=data['presupuesto_max_usd'],
                preferencias=data.get('preferencias') or {},
                notas=data.get('notas', ''),
                tipo_equipo=data.get('tipo_equipo', 'auto'),
            )
        except RecomendacionError as exc:
            raise ValidationError(str(exc)) from exc

        respuesta = resultado_a_respuesta(resultado)
        if data.get('guardar_cotizacion'):
            cliente = _resolver_cliente(request, data.get('cliente_id'))
            try:
                cotizacion = crear_cotizacion(
                    cliente=cliente,
                    uso_pretendido=data['uso_pretendido'],
                    items=[
                        {
                            'producto_id': item['producto'].id_producto,
                            'cantidad': item['cantidad'],
                        }
                        for item in resultado['seleccion']
                    ],
                    presupuesto_max_usd=data['presupuesto_max_usd'],
                    notas=data.get('notas', ''),
                    origen_recomendacion=resultado['origen'],
                    modelo_ia=resultado['modelo'],
                    prompt_version=resultado['prompt_version'],
                    intentos_ia=resultado['intentos'],
                    recomendacion_metadata={
                        'explicacion': resultado['explicacion'],
                        'confianza': resultado['confianza'],
                        'advertencias': respuesta['advertencias'],
                        'fallback': resultado['fallback'],
                        'preferencias': data.get('preferencias') or {},
                    },
                )
            except CotizacionError as exc:
                raise ValidationError(exc.detalles or exc.mensaje) from exc
            respuesta['cotizacion'] = CotizacionSerializer(cotizacion).data

        return Response(respuesta, status=status.HTTP_200_OK)
