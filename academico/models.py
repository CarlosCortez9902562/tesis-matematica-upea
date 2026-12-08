from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class GestionAcademica(models.Model):
    class Estado(models.TextChoices):
        ABIERTA = "ABIERTA", "Abierta"
        CERRADA = "CERRADA", "Cerrada"

    anio = models.PositiveSmallIntegerField(
        "año",
        unique=True,
        validators=[
            MinValueValidator(1900),
            MaxValueValidator(2100),
        ],
    )
    estado = models.CharField(
        "estado",
        max_length=7,
        choices=Estado.choices,
        default=Estado.ABIERTA,
    )

    class Meta:
        verbose_name = "gestión académica"
        verbose_name_plural = "gestiones académicas"
        ordering = ["-anio"]
        permissions = [
    (
        "cerrar_gestionacademica",
        "Puede cerrar una gestión académica",
    ),
    (
        "reabrir_gestionacademica",
        "Puede reabrir una gestión académica",
    ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(anio__gte=1900, anio__lte=2100),
                name="gestion_anio_rango",
            ),
            models.CheckConstraint(
                condition=models.Q(estado__in=["ABIERTA", "CERRADA"]),
                name="gestion_estado_valido",
            ),
        ]

    def __str__(self):
        return f"{self.anio} — {self.get_estado_display()}"


class Curso(models.Model):
    class Grado(models.IntegerChoices):
        PRIMERO = 1, "Primero"
        SEGUNDO = 2, "Segundo"
        TERCERO = 3, "Tercero"
        CUARTO = 4, "Cuarto"
        QUINTO = 5, "Quinto"
        SEXTO = 6, "Sexto"

    grado = models.PositiveSmallIntegerField(
        "grado",
        choices=Grado.choices,
    )
    paralelo = models.CharField(
        "paralelo",
        max_length=10,
        help_text="Identificador del paralelo, por ejemplo: A o B.",
    )

    class Meta:
        verbose_name = "curso"
        verbose_name_plural = "cursos"
        ordering = ["grado", "paralelo"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(grado__gte=1, grado__lte=6),
                name="curso_grado_valido",
            ),
            models.CheckConstraint(
                condition=~models.Q(paralelo=""),
                name="curso_paralelo_no_vacio",
            ),
            models.UniqueConstraint(
                fields=["grado", "paralelo"],
                name="curso_grado_paralelo_unico",
            ),
        ]

    def clean(self):
        super().clean()
        self.paralelo = (self.paralelo or "").strip().upper()

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.get_grado_display()} {self.paralelo}"

class Estudiante(models.Model):
    codigo = models.CharField(
        "código interno",
        max_length=30,
        unique=True,
        help_text="Código del proyecto, por ejemplo: EST-001.",
    )
    activo = models.BooleanField(
        "activo",
        default=True,
    )

    class Meta:
        verbose_name = "estudiante"
        verbose_name_plural = "estudiantes"
        ordering = ["codigo"]
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(codigo=""),
                name="estudiante_codigo_no_vacio",
            ),
        ]

    def clean(self):
        super().clean()
        self.codigo = (self.codigo or "").strip().upper()

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return self.codigo

class Inscripcion(models.Model):
    estudiante = models.ForeignKey(
        Estudiante,
        on_delete=models.PROTECT,
        related_name="inscripciones",
        verbose_name="estudiante",
    )
    gestion = models.ForeignKey(
        GestionAcademica,
        on_delete=models.PROTECT,
        related_name="inscripciones",
        verbose_name="gestión académica",
    )
    curso = models.ForeignKey(
        Curso,
        on_delete=models.PROTECT,
        related_name="inscripciones",
        verbose_name="curso",
    )

    class Meta:
        verbose_name = "inscripción"
        verbose_name_plural = "inscripciones"
        ordering = ["-gestion__anio", "curso__grado",
                    "curso__paralelo", "estudiante__codigo"]
        constraints = [
            models.UniqueConstraint(
                fields=["estudiante", "gestion"],
                name="inscripcion_estudiante_gestion_unica",
            ),
        ]

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return (
            f"{self.estudiante.codigo} — "
            f"{self.gestion.anio} — {self.curso}"
        )


class RegistroDemoMatematica(models.Model):
    """Calificaciones y respuestas ficticias vinculadas a una inscripción."""

    inscripcion = models.OneToOneField(
        Inscripcion, on_delete=models.PROTECT, related_name="registro_demo",
    )
    t1 = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    t2 = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    t3 = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    anual = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    respuestas = models.JSONField(default=list)
    dias_practica = models.CharField(max_length=20, blank=True)
    confianza = models.CharField(max_length=20, blank=True)
    apoyo = models.CharField(max_length=30, blank=True)
    archivo_origen = models.CharField(max_length=255)
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "registro ficticio de Matemática"
        verbose_name_plural = "registros ficticios de Matemática"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(**{f"{campo}__isnull": True})
                | models.Q(**{f"{campo}__gte": 0, f"{campo}__lte": 100}),
                name=f"demo_{campo}_rango",
            )
            for campo in ("t1", "t2", "t3", "anual")
        ]

    def clean(self):
        from django.core.exceptions import ValidationError

        super().clean()
        if self.inscripcion_id and not self.inscripcion.estudiante.codigo.startswith("DEMO-"):
            raise ValidationError("El registro requiere un estudiante con código DEMO-.")
        if (
            not isinstance(self.respuestas, list)
            or len(self.respuestas) != 6
            or any(valor is not None and (type(valor) is not int or valor not in (0, 1))
                   for valor in self.respuestas)
        ):
            raise ValidationError("Se requieren seis puntajes de 0, 1 o sin respuesta.")

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)
