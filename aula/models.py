from django.db import models

USER = "cuentas.Usuario"
REG = "historial.RegistroAnual"
PROTECT = models.PROTECT


class Version(models.Model):
    unidad = models.ForeignKey("historial.UnidadEducativa", on_delete=PROTECT)
    huella = models.CharField(max_length=64, unique=True)
    datos = models.JSONField()
    activa = models.BooleanField(default=False)
    responsable = models.ForeignKey(USER, null=True, on_delete=PROTECT)
    cambiada = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["unidad"],
                condition=models.Q(activa=True),
                name="una_version_t2",
            )
        ]


class Pronostico(models.Model):
    registro = models.ForeignKey(REG, on_delete=PROTECT, related_name="estimaciones")
    version = models.ForeignKey(Version, on_delete=PROTECT)
    t1 = models.DecimalField(max_digits=5, decimal_places=2)
    probabilidades = models.JSONField()
    nivel = models.CharField(max_length=2)
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["registro", "version", "t1"], name="pronostico_inmutable"
            )
        ]


class Lote(models.Model):
    curso = models.ForeignKey("historial.CursoUnidad", on_delete=PROTECT)
    autor = models.ForeignKey(USER, on_delete=PROTECT)
    huella = models.CharField(max_length=64)
    fecha = models.DateTimeField(auto_now_add=True)
    estado = models.CharField(max_length=22, default="En revisión")
    filas = models.JSONField()
    errores = models.JSONField(default=list)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["curso", "huella"],
                condition=models.Q(estado="Confirmado"),
                name="lote_unico",
            )
        ]


class Cambio(models.Model):
    registro = models.ForeignKey(REG, on_delete=PROTECT, related_name="cambios_t2")
    autor = models.ForeignKey(USER, on_delete=PROTECT)
    lote = models.ForeignKey(Lote, null=True, on_delete=PROTECT)
    fecha = models.DateTimeField(auto_now_add=True)
    antes = models.JSONField()
    despues = models.JSONField()
    motivo = models.CharField(max_length=250)


class Evidencia(models.Model):
    registro = models.ForeignKey(REG, on_delete=PROTECT, related_name="evidencias")
    docente = models.ForeignKey(USER, on_delete=PROTECT)
    tema = models.CharField(max_length=90)
    detalle = models.TextField()
    fecha = models.DateTimeField(auto_now_add=True)


class Actividad(models.Model):
    registro = models.ForeignKey(REG, on_delete=PROTECT, related_name="tareas")
    docente = models.ForeignKey(USER, on_delete=PROTECT, related_name="+")
    evidencia = models.ForeignKey(Evidencia, null=True, on_delete=PROTECT)
    tema = models.CharField(max_length=90)
    decision = models.CharField(max_length=200)
    ejercicio = models.TextField()
    fecha = models.DateTimeField(auto_now_add=True)
    respuesta = models.TextField(blank=True)
    enviada = models.DateTimeField(null=True)
    devolucion = models.TextField(blank=True)
    revisada = models.DateTimeField(null=True)
    revisor = models.ForeignKey(USER, null=True, on_delete=PROTECT, related_name="+")

    @property
    def estado(self):
        return (
            "Cerrado"
            if self.revisada
            else "Por devolver"
            if self.enviada
            else "Por resolver"
        )


class Proyeccion(models.Model):
    registro = models.ForeignKey(REG, on_delete=PROTECT, related_name="proyecciones")
    version = models.ForeignKey(Version, on_delete=PROTECT)
    destino = models.CharField(max_length=6)
    corte = models.PositiveSmallIntegerField()
    entradas = models.JSONField()
    puntos = models.FloatField(null=True)
    probabilidades = models.JSONField(default=list)
    fecha = models.DateTimeField(auto_now_add=True)
    clave = models.CharField(max_length=64, unique=True)


class PerfilAlumno(models.Model):
    usuario = models.OneToOneField(USER, on_delete=PROTECT, related_name="personal")
    apodo = models.CharField(max_length=40, blank=True)
    foto = models.BinaryField(null=True)


class Rectificacion(models.Model):
    usuario = models.ForeignKey(USER, on_delete=PROTECT, related_name="+")
    autor = models.ForeignKey(USER, on_delete=PROTECT)
    antes = models.CharField(max_length=150)
    despues = models.CharField(max_length=150)
    motivo = models.CharField(max_length=250)
    fecha = models.DateTimeField(auto_now_add=True)


class Avance(models.Model):
    curso = models.ForeignKey(
        "historial.CursoUnidad", on_delete=PROTECT, related_name="avances"
    )
    tema = models.CharField(max_length=90)
    docente = models.ForeignKey(USER, on_delete=PROTECT)
    fecha = models.DateField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["curso", "tema"], name="tema_por_curso")
        ]


class Puntaje(models.Model):
    evidencia = models.OneToOneField(
        Evidencia, on_delete=PROTECT, related_name="puntaje"
    )
    trimestre = models.PositiveSmallIntegerField()
    fecha = models.DateField()
    obtenido = models.DecimalField(max_digits=7, decimal_places=2)
    maximo = models.DecimalField(max_digits=7, decimal_places=2)
    peso = models.DecimalField(max_digits=5, decimal_places=2, null=True)
    origen = models.CharField(max_length=30, default="Manual")

    @property
    def porcentaje(self):
        return round(100 * self.obtenido / self.maximo, 2)


class Calculo(models.Model):
    registro = models.ForeignKey(REG, on_delete=PROTECT, related_name="calculos")
    autor = models.ForeignKey(USER, on_delete=PROTECT)
    regla = models.CharField(max_length=250)
    valor = models.DecimalField(max_digits=5, decimal_places=2)
    componentes = models.JSONField()
    fecha = models.DateTimeField(auto_now_add=True)
    confirmado = models.BooleanField(default=False)


class Fuente(models.Model):
    registro = models.OneToOneField(REG, on_delete=PROTECT, related_name="fuente")
    archivo = models.CharField(max_length=255)
    huella = models.CharField(max_length=64)
    fila = models.IntegerField()
    estado = models.CharField(max_length=60)
    nombre = models.CharField(max_length=150)
    incidencias = models.JSONField(default=list)


class AjustePuntaje(models.Model):
    puntaje = models.ForeignKey(Puntaje, on_delete=PROTECT, related_name="ajustes")
    autor = models.ForeignKey(USER, on_delete=PROTECT)
    fecha = models.DateTimeField(auto_now_add=True)
    previo = models.JSONField()
    nuevo = models.JSONField()
    motivo = models.CharField(max_length=250)
