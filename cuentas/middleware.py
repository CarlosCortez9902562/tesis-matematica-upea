from django.shortcuts import redirect


class CambioClaveInicialMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if (request.user.is_authenticated and request.user.is_active
                and request.user.cambiar_clave
                and request.path not in ('/acceso/cambiar-clave/', '/salir/')
                and not request.path.startswith('/static/')):
            return redirect('/acceso/cambiar-clave/')
        return self.get_response(request)
