from django import forms
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.utils import timezone

from preventa.validators import validar_nombre_persona

from .models import PerfilUsuario

admin.site.site_header = 'Mad Store Gamer - Administración'
admin.site.site_title = 'Mad Store Gamer'
admin.site.index_title = 'Panel de control'

admin.site.unregister(User)


class UserAdminForm(forms.ModelForm):
    class Meta:
        model = User
        fields = '__all__'

    def _validar_nombre(self, campo):
        valor = (self.cleaned_data.get(campo) or '').strip()
        if not valor:
            return ''
        try:
            return validar_nombre_persona(valor, max_length=16)
        except ValidationError as exc:
            raise forms.ValidationError(exc.messages)

    def clean_first_name(self):
        return self._validar_nombre('first_name')

    def clean_last_name(self):
        return self._validar_nombre('last_name')

    def clean_username(self):
        valor = (self.cleaned_data.get('username') or '').strip()
        if any(ch.isspace() for ch in valor):
            raise forms.ValidationError('El usuario no puede contener espacios.')
        if len(valor) > 16:
            raise forms.ValidationError(
                'Este campo debe tener como máximo 16 caracteres.'
            )
        return valor


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    form = UserAdminForm
    list_display = (
        'username',
        'email',
        'first_name',
        'is_staff',
        'is_active',
        'email_verificado',
        'roles',
    )
    list_filter = ('is_staff', 'is_active', 'groups')
    search_fields = ('username', 'email', 'first_name', 'last_name')
    actions = ('marcar_email_verificado', 'marcar_email_no_verificado')

    @admin.display(description='Roles')
    def roles(self, obj):
        nombres = obj.groups.values_list('name', flat=True)
        return ', '.join(nombres) or '-'

    @admin.display(description='Correo verificado', boolean=True)
    def email_verificado(self, obj):
        try:
            return obj.perfil.email_verificado
        except PerfilUsuario.DoesNotExist:
            return False

    @admin.action(description='Marcar correo como verificado')
    def marcar_email_verificado(self, request, queryset):
        for user in queryset:
            PerfilUsuario.objects.update_or_create(
                usuario=user,
                defaults={
                    'email_verificado': True,
                    'email_verificado_en': timezone.now(),
                },
            )

    @admin.action(description='Marcar correo como no verificado')
    def marcar_email_no_verificado(self, request, queryset):
        for user in queryset:
            PerfilUsuario.objects.update_or_create(
                usuario=user,
                defaults={
                    'email_verificado': False,
                    'email_verificado_en': None,
                },
            )
