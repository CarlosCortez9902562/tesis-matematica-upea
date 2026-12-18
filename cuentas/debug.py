from django.views.debug import SafeExceptionReporterFilter


class FiltroCredenciales(SafeExceptionReporterFilter):
    def is_active(self, request):
        return True
