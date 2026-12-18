from django.contrib.auth.models import AbstractUser
from django.db import models


class Usuario(AbstractUser):
    """Usuario del sistema de apoyo al seguimiento académico."""

    class Perfil(models.TextChoices):
        ADMIN = 'ADMIN', 'Administrador general'
        DIRECTOR = 'DIRECTOR', 'Director'
        DOCENTE = 'DOCENTE', 'Docente'
        ESTUDIANTE = 'ESTUDIANTE', 'Estudiante'

    perfil = models.CharField(max_length=12, choices=Perfil.choices, blank=True)
    codigo = models.CharField(max_length=80, null=True, blank=True)
    unidad = models.ForeignKey('historial.UnidadEducativa', null=True, blank=True, on_delete=models.PROTECT, related_name='cuentas')
    alumno = models.OneToOneField('historial.Alumno', null=True, blank=True, on_delete=models.PROTECT, related_name='cuenta')
    cambiar_clave = models.BooleanField(default=False)

    class Meta:
        verbose_name = "usuario"
        verbose_name_plural = "usuarios"
        constraints = [models.UniqueConstraint(fields=['unidad', 'codigo'], name='cuenta_codigo_unidad_unico')]


class CorrelativoCuenta(models.Model):
    unidad = models.ForeignKey('historial.UnidadEducativa', on_delete=models.PROTECT)
    perfil = models.CharField(max_length=12)
    ultimo = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['unidad', 'perfil'], name='correlativo_unidad_perfil')]
