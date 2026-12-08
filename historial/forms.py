from pathlib import Path
from zipfile import ZipFile, BadZipFile
from django import forms
from .models import Documento, Intervencion, UnidadEducativa


def colegios_para(usuario):
    from cuentas.acceso import unidades_para
    return unidades_para(usuario)


class SeleccionForm(forms.Form):
    colegio = forms.ModelChoiceField(label='Unidad educativa', queryset=UnidadEducativa.objects.none())
    gestion = forms.IntegerField(label='Gestión actual', min_value=1902, max_value=2100, initial=2026)
    grado = forms.TypedChoiceField(label='Grado actual', choices=[(i, f'{i}.º de Secundaria') for i in range(1, 7)], coerce=int, initial=5)
    paralelo = forms.CharField(label='Paralelo actual', max_length=10, initial='A')

    def __init__(self, *args, usuario, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['colegio'].queryset = colegios_para(usuario)
        self.usuario = usuario

    def clean(self):
        from cuentas.acceso import comprobar_curso
        from django.core.exceptions import PermissionDenied
        datos = super().clean()
        if all(campo in datos for campo in ('colegio', 'gestion', 'grado', 'paralelo')):
            try:
                comprobar_curso(self.usuario, datos['colegio'], datos['gestion'], datos['grado'], datos['paralelo'])
            except PermissionDenied:
                raise forms.ValidationError('Selecciona uno de tus cursos autorizados.')
        return datos

    def clean_paralelo(self):
        return self.cleaned_data['paralelo'].strip().upper()


class CargaForm(SeleccionForm):
    archivo = forms.FileField(label='Historial XLSX', widget=forms.ClearableFileInput(attrs={'accept': '.xlsx'}))


class DocumentoForm(forms.ModelForm):
    class Meta:
        model = Documento
        fields = ('tipo', 'titulo', 'curso', 'archivo')

    def __init__(self, *args, usuario=None, colegio=None, **kwargs):
        super().__init__(*args, **kwargs)
        from cuentas.acceso import cursos_para, perfil
        if usuario is not None:
            self.fields['curso'].queryset = cursos_para(usuario).filter(unidad=colegio)
            self.fields['curso'].required = perfil(usuario) == 'DOCENTE'
        else:
            self.fields['curso'].queryset = self.fields['curso'].queryset.none()

    def clean_archivo(self):
        archivo = self.cleaned_data['archivo']
        ext = Path(archivo.name).suffix.lower()
        if ext not in ('.pdf', '.docx', '.xlsx', '.mp3', '.m4a', '.mp4', '.wav') or not 0 < archivo.size <= 20*1024**2:
            raise forms.ValidationError('Adjunte PDF, DOCX, XLSX o audio MP3/M4A/MP4/WAV de hasta 20 MB.')
        inicio = archivo.read(16)
        archivo.seek(0)
        valido = False
        if ext == '.pdf':
            valido = inicio.startswith(b'%PDF-')
        elif ext in ('.docx', '.xlsx'):
            try:
                with ZipFile(archivo) as z:
                    valido = '[Content_Types].xml' in z.namelist() and (
                        'word/document.xml' in z.namelist() if ext == '.docx' else 'xl/workbook.xml' in z.namelist())
                    valido = valido and sum(i.file_size for i in z.infolist()) <= 50*1024**2
            except (BadZipFile, OSError):
                valido = False
            archivo.seek(0)
        elif ext in ('.m4a', '.mp4'):
            valido = inicio[4:8] == b'ftyp'
        elif ext == '.wav':
            valido = inicio[:4] == b'RIFF' and inicio[8:12] == b'WAVE'
        elif ext == '.mp3':
            valido = inicio.startswith(b'ID3') or (len(inicio) >= 2 and inicio[0] == 255 and inicio[1] & 224 == 224)
        if not valido:
            raise forms.ValidationError('El contenido no coincide con la extensión del documento.')
        return archivo


class IntervencionForm(forms.ModelForm):
    class Meta:
        model = Intervencion
        fields = ('descripcion',)
        labels = {'descripcion': 'Apoyo acordado y observaciones del docente'}
        widgets = {'descripcion': forms.Textarea(attrs={'rows': 4, 'maxlength': 2000})}
