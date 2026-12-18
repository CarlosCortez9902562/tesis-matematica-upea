from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm

from academico.models import GestionAcademica
from cuentas.acceso import perfil
from historial.contenidos import CONTENIDOS
from historial.models import CursoUnidad, UnidadEducativa


class Acceso(AuthenticationForm):
    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if perfil(user) not in ("ADMIN", "DOCENTE", "ESTUDIANTE"):
            raise forms.ValidationError(
                "Solicita al administrador uno de los tres perfiles de Aula."
            )


class Unidad(forms.ModelForm):
    class Meta:
        model = UnidadEducativa
        fields = ["codigo", "nombre", "anio_creacion"]


class Gestion(forms.Form):
    anio = forms.IntegerField(
        label="Gestión", min_value=1900, max_value=2100, initial=2027
    )
    estado = forms.ChoiceField(choices=GestionAcademica.Estado.choices)


class Curso(forms.Form):
    unidad = forms.ModelChoiceField(queryset=UnidadEducativa.objects.all())
    gestion = forms.IntegerField(
        label="Gestión", min_value=1900, max_value=2100, initial=2027
    )
    grado = forms.TypedChoiceField(choices=[(4, "4.º"), (5, "5.º")], coerce=int)
    paralelo = forms.ChoiceField(choices=[("A", "A"), ("B", "B")])


def ofertas():
    return CursoUnidad.objects.filter(
        activo=True, curso__grado__in=(4, 5), curso__paralelo__in=["A", "B"]
    ).select_related("unidad", "curso", "gestion")


class Persona(forms.Form):
    curso = forms.ModelChoiceField(queryset=ofertas())
    rol = forms.ChoiceField(
        choices=[("ESTUDIANTE", "Estudiante"), ("DOCENTE", "Docente de Matemática")]
    )
    codigo = forms.RegexField(
        r"^[A-Za-z0-9_.-]+$", max_length=30, label="Código interno único en la unidad"
    )
    nombres = forms.CharField(max_length=150, required=False, label="Nombre opcional")


class Asignar(forms.Form):
    docente = forms.ModelChoiceField(
        queryset=get_user_model().objects.filter(perfil="DOCENTE", is_active=True)
    )
    curso = forms.ModelChoiceField(queryset=ofertas())
    activa = forms.TypedChoiceField(
        label="Acceso", choices=[(1, "Asignar"), (0, "Quitar")], coerce=int
    )

    def clean(self):
        d = super().clean()
        if (
            d.get("docente")
            and d.get("curso")
            and d["docente"].unidad_id != d["curso"].unidad_id
        ):
            raise forms.ValidationError("El docente pertenece a otra unidad.")
        return d


class Nota(forms.Form):
    t1 = forms.DecimalField(
        label="Nota oficial T1",
        decimal_places=2,
        min_value=0,
        max_value=100,
        localize=True,
    )
    t2 = forms.DecimalField(
        label="T2 observado (opcional)",
        decimal_places=2,
        min_value=0,
        max_value=100,
        required=False,
        localize=True,
    )
    t3 = forms.DecimalField(
        label="T3 oficial",
        min_value=0,
        max_value=100,
        decimal_places=2,
        localize=True,
        required=False,
    )
    anual = forms.DecimalField(
        label="Final oficial",
        min_value=0,
        max_value=100,
        decimal_places=2,
        localize=True,
        required=False,
    )
    motivo = forms.CharField(
        label="Motivo si corriges una nota", required=False, max_length=250
    )


def temas(grado):
    return ["Ecuaciones de primer grado"] + [x[2] for x in CONTENIDOS[grado]]
