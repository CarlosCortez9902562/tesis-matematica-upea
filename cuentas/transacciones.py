from functools import wraps
from time import sleep

from django.core.exceptions import ValidationError
from django.db import OperationalError


def reintentar_escritura(funcion):
    """Reintenta una transacción completa ante bloqueos o serialización."""
    @wraps(funcion)
    def ejecutar(*args, **kwargs):
        for intento in range(3):
            try:
                return funcion(*args, **kwargs)
            except OperationalError as error:
                codigo = getattr(error.__cause__, 'sqlstate', None)
                bloqueada = 'locked' in str(error).lower() or 'busy' in str(error).lower()
                if not bloqueada and codigo not in ('40001', '40P01'):
                    raise
                if intento == 2:
                    raise ValidationError('Otra operación está actualizando estos datos. Revisa y confirma nuevamente.') from error
                sleep(0.05 * (intento + 1))
    return ejecutar
