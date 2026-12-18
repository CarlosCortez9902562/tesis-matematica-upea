from django.contrib.auth.views import LoginView, LogoutView, PasswordChangeView
from django.urls import path

from . import views as v
from . import portal as p
from .forms import Acceso


class Clave(PasswordChangeView):
    template_name = "aula/acceso.html"
    success_url = "/"

    def form_valid(self, form):
        result = super().form_valid(form)
        self.request.user.cambiar_clave = False
        self.request.user.save(update_fields=["cambiar_clave"])
        return result


urlpatterns = [
    path("mi-curso/", p.propio, name="micurso"),
    path("progreso/", p.propio, {"progreso": True}, name="progreso"),
    path("perfil/", p.editar, name="perfil"),
    path("avatar/", p.avatar, name="avatar"),
    path("curso/<int:pk>/temas/", p.temas, name="temario"),
    path("prediccion/", p.analitica, {"pred": True}, name="prediccion"),
    path("estadisticas/", p.analitica, name="estadisticas"),
    path("", v.inicio, name="inicio"),
    path(
        "acceso/",
        LoginView.as_view(template_name="aula/acceso.html", authentication_form=Acceso),
        name="acceso",
    ),
    path("salir/", LogoutView.as_view(next_page="/acceso/"), name="salir"),
    path("acceso/cambiar-clave/", Clave.as_view(), name="clave"),
    path("gestion/", v.gestion, name="gestion"),
    path("curso/<int:pk>/", v.curso, name="curso"),
    path("ficha/<int:pk>/", v.ficha, name="ficha"),
    path("practica/", v.practica, name="practica"),
    path("practica/<int:pk>/", v.practica, name="resolver"),
]
