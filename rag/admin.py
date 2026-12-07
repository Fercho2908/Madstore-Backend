from django import forms
from django.contrib import admin

from .embeddings import embed_texts
from .models import DocumentoRAG


class DocumentoRAGAdminForm(forms.ModelForm):
    class Meta:
        model = DocumentoRAG
        fields = ('titulo', 'tipo_doc', 'contenido_texto')

    def clean(self):
        cleaned_data = super().clean()
        contenido = cleaned_data.get('contenido_texto')
        if not contenido:
            return cleaned_data

        contenido_anterior = None
        if self.instance.pk:
            contenido_anterior = (
                DocumentoRAG.objects.filter(pk=self.instance.pk)
                .values_list('contenido_texto', flat=True)
                .first()
            )

        if self.instance.embedding_vector is None or contenido_anterior != contenido:
            try:
                self.instance.embedding_vector = embed_texts(
                    [contenido],
                    task_type='RETRIEVAL_DOCUMENT',
                )[0]
            except Exception as exc:
                raise forms.ValidationError(
                    f'No se pudo generar el embedding: {exc}',
                ) from exc

        return cleaned_data


@admin.register(DocumentoRAG)
class DocumentoRAGAdmin(admin.ModelAdmin):
    form = DocumentoRAGAdminForm
    list_display = ('id_documento', 'titulo', 'tipo_doc', 'fecha_carga')
    list_filter = ('tipo_doc',)
    search_fields = ('titulo', 'contenido_texto')
    readonly_fields = ('fecha_carga',)
