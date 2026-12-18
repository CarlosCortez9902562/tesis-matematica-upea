from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm

from historial.models import Alumno, AsignacionDocente, CursoUnidad, RegistroAnual, UnidadEducativa
from .acceso import cursos_para, perfil, unidades_para


class AccesoForm(AuthenticationForm):
    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if not user.is_superuser and not user.perfil:
            raise forms.ValidationError('La cuenta requiere asignación de perfil por el administrador.')


class UnidadForm(forms.Form):
    codigo = forms.CharField(label='Identificador institucional', max_length=30)
    nombre = forms.CharField(label='Nombre de la unidad educativa', max_length=180)
    anio = forms.IntegerField(label='Año de creación', min_value=1000, max_value=9999)
    director = forms.CharField(label='Nombre del primer director', max_length=150)


class CursoForm(forms.Form):
    unidad = forms.ModelChoiceField(label='Unidad educativa', queryset=UnidadEducativa.objects.none())
    anio = forms.IntegerField(label='Gestión escolar', min_value=1900, max_value=2100, initial=2026)
    grado = forms.TypedChoiceField(choices=[(i, f'{i}.º de Secundaria') for i in range(1, 7)], coerce=int)
    paralelo = forms.ChoiceField(choices=[('A', 'A'), ('B', 'B')])
    codigo = forms.CharField(label='Código de curso (opcional)', required=False, max_length=80)

    def __init__(self, *args, usuario, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['unidad'].queryset = unidades_para(usuario)
        if perfil(usuario) != 'ADMIN':
            self.fields['unidad'].initial = usuario.unidad_id


class PersonaForm(forms.Form):
    unidad = forms.ModelChoiceField(label='Unidad educativa', queryset=UnidadEducativa.objects.none())
    rol = forms.ChoiceField(label='Perfil')
    codigo = forms.CharField(label='Código (vacío para generar)', max_length=30, required=False)
    nombres = forms.CharField(label='Nombres y apellidos', max_length=150, required=False)
    curso = forms.ModelChoiceField(label='Curso inicial', queryset=CursoUnidad.objects.none(), required=False)

    def __init__(self, *args, usuario, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['unidad'].queryset = unidades_para(usuario)
        self.fields['curso'].queryset = cursos_para(usuario)
        roles = [('ESTUDIANTE', 'Estudiante')]
        if perfil(usuario) in ('ADMIN', 'DIRECTOR'):
            roles.insert(0, ('DOCENTE', 'Docente'))
        if perfil(usuario) == 'ADMIN':
            roles.insert(0, ('DIRECTOR', 'Director'))
        self.fields['rol'].choices = roles
        if perfil(usuario) != 'ADMIN':
            self.fields['unidad'].initial = usuario.unidad_id

    def clean(self):
        datos = super().clean()
        curso = datos.get('curso')
        unidad = datos.get('unidad')
        if datos.get('rol') in ('DOCENTE', 'ESTUDIANTE') and not curso:
            self.add_error('curso', 'Selecciona el curso de la asignación o inscripción inicial.')
        if curso and unidad and curso.unidad_id != unidad.pk:
            self.add_error('curso', 'El curso debe pertenecer a la unidad seleccionada.')
        return datos


class CuentaEdicionForm(forms.ModelForm):
    class Meta:
        model = get_user_model()
        fields = ('username', 'first_name', 'last_name', 'is_active')
        labels = {'username': 'Nombre de usuario', 'first_name': 'Nombres', 'last_name': 'Apellidos', 'is_active': 'Cuenta activa'}

    def clean_username(self):
        return self.cleaned_data['username'].strip().lower()


class AsignacionForm(forms.Form):
    docente = forms.ModelChoiceField(queryset=get_user_model().objects.none())
    curso = forms.ModelChoiceField(queryset=CursoUnidad.objects.none())

    def __init__(self, *args, usuario, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['docente'].queryset = get_user_model().objects.filter(perfil='DOCENTE', is_active=True, unidad__in=unidades_para(usuario))
        self.fields['curso'].queryset = cursos_para(usuario)

    def clean(self):
        datos = super().clean()
        if datos.get('docente') and datos.get('curso') and datos['docente'].unidad_id != datos['curso'].unidad_id:
            raise forms.ValidationError('El docente y el curso deben pertenecer a la misma unidad.')
        return datos


class PerfilForm(forms.Form):
    rol = forms.ChoiceField(label='Perfil', choices=get_user_model().Perfil.choices)
    unidad = forms.ModelChoiceField(queryset=UnidadEducativa.objects.all(), required=False)
    alumno = forms.ModelChoiceField(label='Identidad estudiantil existente', queryset=Alumno.objects.select_related('colegio'), required=False)
    curso = forms.ModelChoiceField(label='Curso para asignación o inscripción', queryset=CursoUnidad.objects.filter(activo=True).select_related('unidad', 'gestion', 'curso'), required=False)

    def clean(self):
        datos = super().clean()
        rol, unidad, alumno, curso = (datos.get(c) for c in ('rol', 'unidad', 'alumno', 'curso'))
        if rol != 'ADMIN' and not unidad:
            self.add_error('unidad', 'El perfil requiere una unidad educativa.')
        if rol == 'DOCENTE' and not curso:
            self.add_error('curso', 'Selecciona la asignación inicial del docente.')
        if rol == 'ESTUDIANTE' and not alumno:
            self.add_error('alumno', 'Vincula la identidad estudiantil que ya existe en la unidad.')
        if curso and unidad and curso.unidad_id != unidad.pk:
            self.add_error('curso', 'El curso pertenece a otra unidad.')
        if alumno and unidad and alumno.colegio_id != unidad.pk:
            self.add_error('alumno', 'La identidad estudiantil pertenece a otra unidad.')
        if rol == 'DIRECTOR' and unidad and not unidad.anio_creacion:
            self.add_error('unidad', 'Completa primero el año de creación de la unidad.')
        return datos


class CursoEdicionForm(forms.ModelForm):
    class Meta:
        model = CursoUnidad
        fields = ('codigo', 'activo')
        labels = {'codigo': 'Código de curso', 'activo': 'Curso activo'}


class UnidadEdicionForm(forms.ModelForm):
    class Meta:
        model = UnidadEducativa
        fields = ('nombre', 'anio_creacion')
        labels = {'anio_creacion': 'Año de creación (cuatro cifras)'}

    def clean_anio_creacion(self):
        anio = self.cleaned_data['anio_creacion']
        if anio is None:
            raise forms.ValidationError('Completa el año de creación.')
        return anio


class CambioCursoForm(forms.Form):
    registro = forms.ModelChoiceField(label='Inscripción actual', queryset=RegistroAnual.objects.none())
    curso = forms.ModelChoiceField(label='Curso de destino', queryset=CursoUnidad.objects.none())

    def __init__(self, *args, usuario, **kwargs):
        from .acceso import registros_para
        super().__init__(*args, **kwargs)
        self.fields['registro'].queryset = registros_para(usuario).select_related('alumno', 'curso_unidad')
        self.fields['registro'].label_from_instance = lambda r: f'{r.alumno.codigo} · {r.gestion} · {r.grado}.º {r.paralelo}'
        self.fields['curso'].queryset = cursos_para(usuario)

    def clean(self):
        datos = super().clean()
        registro, curso = datos.get('registro'), datos.get('curso')
        if registro and curso and (registro.alumno.colegio_id != curso.unidad_id or registro.gestion != curso.gestion.anio):
            raise forms.ValidationError('El cambio de curso debe conservar la unidad y la gestión de la inscripción.')
        return datos
