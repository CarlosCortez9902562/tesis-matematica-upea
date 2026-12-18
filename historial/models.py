import uuid
from pathlib import Path

from django.conf import settings
from django.core.validators import MinValueValidator, MaxValueValidator
from django.db import models


class UnidadEducativa(models.Model):
    codigo = models.CharField(max_length=30, unique=True, verbose_name='Código institucional')
    nombre = models.CharField(max_length=180)
    es_demostracion = models.BooleanField(default=False, verbose_name='Datos ficticios de demostración')
    anio_creacion = models.PositiveSmallIntegerField(null=True, blank=True, validators=[MinValueValidator(1000), MaxValueValidator(9999)])
    operativa = models.BooleanField(default=False)
    usuarios = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name='colegios_historial')

    class Meta:
        ordering = ['nombre']
        verbose_name = 'unidad educativa'
        verbose_name_plural = 'unidades educativas'

    def __str__(self):
        return f'{self.nombre} ({self.codigo})'

    def save(self, *args, **kwargs):
        self.nombre = self.nombre.strip().upper()
        self.codigo = self.codigo.strip().upper()
        return super().save(*args, **kwargs)

    def clean(self):
        from django.core.exceptions import ValidationError
        self.nombre = self.nombre.strip().upper()
        self.codigo = self.codigo.strip().upper()
        if self.operativa:
            if self.anio_creacion is None:
                raise ValidationError('Completa el año de creación de la unidad operativa.')
            if not self.pk or not self.cuentas.filter(perfil='DIRECTOR', is_active=True).exists():
                raise ValidationError('La unidad operativa debe conservar al menos un director activo.')


class Alumno(models.Model):
    colegio = models.ForeignKey(UnidadEducativa, on_delete=models.PROTECT, related_name='alumnos')
    codigo = models.CharField(max_length=30)

    class Meta:
        ordering = ['codigo']
        constraints = [models.UniqueConstraint(fields=['colegio', 'codigo'], name='hist_alumno_colegio_codigo')]

    def __str__(self):
        return self.codigo


class RegistroAnual(models.Model):
    SITUACIONES = [(x, x.title()) for x in ('CONTINUA', 'NUEVO', 'TRASLADO', 'RETIRADO')]
    alumno = models.ForeignKey(Alumno, on_delete=models.PROTECT, related_name='registros')
    gestion = models.PositiveSmallIntegerField(validators=[MinValueValidator(1900), MaxValueValidator(2100)])
    grado = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(6)])
    paralelo = models.CharField(max_length=10)
    situacion = models.CharField(max_length=10, choices=SITUACIONES)
    t1 = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    t2 = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    t3 = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    anual = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    procedencia = models.CharField(max_length=180, blank=True)
    observacion = models.CharField(max_length=300, blank=True)
    archivo_origen = models.CharField(max_length=255)
    actualizado = models.DateTimeField(auto_now=True)
    curso_unidad = models.ForeignKey('CursoUnidad', null=True, blank=True, on_delete=models.PROTECT, related_name='inscripciones')

    class Meta:
        ordering = ['-gestion', 'grado', 'paralelo', 'alumno__codigo']
        constraints = [
            models.UniqueConstraint(fields=['alumno', 'gestion'], name='hist_alumno_gestion'),
            models.CheckConstraint(condition=models.Q(grado__gte=1, grado__lte=6), name='hist_grado_rango'),
            models.CheckConstraint(condition=models.Q(gestion__gte=1900, gestion__lte=2100), name='hist_gestion_rango'),
            *[models.CheckConstraint(
                condition=models.Q(**{f'{c}__isnull': True}) | models.Q(**{f'{c}__gte': 0, f'{c}__lte': 100}),
                name=f'hist_{c}_rango',
            ) for c in ('t1', 't2', 't3', 'anual')],
        ]

    def save(self, *args, **kwargs):
        from cuentas.services import vincular_registro
        vincular_registro(self)
        if kwargs.get('update_fields') is not None:
            kwargs['update_fields'] = set(kwargs['update_fields']) | {'curso_unidad'}
        return super().save(*args, **kwargs)


def ruta_documento(instance, filename):
    return f'historial_privado/{instance.colegio_id}/{uuid.uuid4().hex}{Path(filename).suffix.lower()}'


class Documento(models.Model):
    TIPOS = [('ENTREVISTA', 'Entrevista al docente'), ('ENCUESTA', 'Encuesta estudiantil'),
             ('DIAGNOSTICO', 'Prueba diagnóstica'), ('ANEXO', 'Otro anexo')]
    colegio = models.ForeignKey(UnidadEducativa, on_delete=models.PROTECT, related_name='documentos')
    tipo = models.CharField(max_length=12, choices=TIPOS)
    titulo = models.CharField(max_length=150)
    archivo = models.FileField(upload_to=ruta_documento)
    nombre_original = models.CharField(max_length=255)
    autor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    creado = models.DateTimeField(auto_now_add=True)
    curso = models.ForeignKey('CursoUnidad', null=True, blank=True, on_delete=models.PROTECT, related_name='documentos')

    class Meta:
        ordering = ['-creado']


class Intervencion(models.Model):
    registro = models.ForeignKey(RegistroAnual, on_delete=models.PROTECT, related_name='intervenciones')
    descripcion = models.TextField(max_length=2000)
    autor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-creado']


class EvaluacionContenido(models.Model):
    registro = models.ForeignKey(RegistroAnual, on_delete=models.PROTECT, related_name='evaluaciones')
    contenido = models.CharField(max_length=20)
    obtenido = models.DecimalField(max_digits=6, decimal_places=2)
    maximo = models.DecimalField(max_digits=6, decimal_places=2)
    observacion = models.CharField(max_length=300, blank=True)
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['registro', 'contenido'], name='hist_eval_contenido_unico'),
            models.CheckConstraint(condition=models.Q(obtenido__gte=0, maximo__gt=0) & models.Q(obtenido__lte=models.F('maximo')), name='hist_eval_puntaje_rango'),
        ]


class ContextoEstudio(models.Model):
    registro = models.OneToOneField(RegistroAnual, on_delete=models.PROTECT, related_name='contexto_estudio')
    dias_practica = models.CharField(max_length=20, blank=True)
    confianza = models.CharField(max_length=20, blank=True)
    apoyo = models.CharField(max_length=30, blank=True)
    actualizado = models.DateTimeField(auto_now=True)


class CursoUnidad(models.Model):
    unidad = models.ForeignKey(UnidadEducativa, on_delete=models.PROTECT, related_name='cursos')
    gestion = models.ForeignKey('academico.GestionAcademica', on_delete=models.PROTECT)
    curso = models.ForeignKey('academico.Curso', on_delete=models.PROTECT)
    codigo = models.CharField(max_length=80)
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ['-gestion__anio', 'curso__grado', 'curso__paralelo']
        constraints = [
            models.UniqueConstraint(fields=['unidad', 'gestion', 'curso'], name='oferta_unidad_gestion_curso'),
            models.UniqueConstraint(fields=['unidad', 'gestion', 'codigo'], name='oferta_codigo_gestion_unico'),
        ]

    def __str__(self):
        return f'{self.unidad.codigo} · {self.codigo} · {self.gestion.anio} · {self.curso}'


class AsignacionDocente(models.Model):
    docente = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='asignaciones')
    curso = models.ForeignKey(CursoUnidad, on_delete=models.PROTECT, related_name='asignaciones')
    activa = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['docente', 'curso'], name='asignacion_docente_curso_unica')]


class MovimientoInscripcion(models.Model):
    registro = models.ForeignKey(RegistroAnual, on_delete=models.PROTECT, related_name='movimientos')
    origen = models.ForeignKey(CursoUnidad, on_delete=models.PROTECT, related_name='salidas')
    destino = models.ForeignKey(CursoUnidad, on_delete=models.PROTECT, related_name='entradas')
    autor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    creado = models.DateTimeField(auto_now_add=True)


class BajaUnidad(models.Model):
    codigo = models.CharField(max_length=30, unique=True)
    fecha = models.DateTimeField(auto_now_add=True)


class Autoevaluacion(models.Model):
    registro = models.ForeignKey(RegistroAnual, on_delete=models.CASCADE, related_name='autoevaluaciones')
    grado = models.PositiveSmallIntegerField()
    trimestre = models.PositiveSmallIntegerField()
    respuestas = models.JSONField(default=dict)

    class Meta:
        ordering = ['trimestre']
        constraints = [models.UniqueConstraint(fields=['registro', 'grado', 'trimestre'], name='autoevaluacion_registro_trimestre')]

    @property
    def detalle(self):
        from .preguntas import preguntas
        return [(tema, self.respuestas.get(clave, 'Pendiente')) for clave, tema, _ in preguntas(self.grado)]
