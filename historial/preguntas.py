"""Autoevaluación de Matemática. Ítems propios basados en el plan aportado, pp. 39–45."""

BANCO = {
    1: [
        ('Enteros', '¿Ubico un número negativo en la recta numérica?'),
        ('Ángulos', '¿Distingo un ángulo recto de uno agudo en un dibujo?'),
        ('Plano cartesiano', '¿Marco un punto cuando conozco sus dos coordenadas?'),
        ('Fracciones', '¿Simplifico una fracción conservando su valor?'),
        ('Decimales', '¿Calculo el cambio de una compra con precios decimales?'),
        ('Proporcionalidad', '¿Uso una proporción para ajustar las cantidades de una receta?'),
        ('Triángulos', '¿Reconozco dos triángulos semejantes aunque tengan distinto tamaño?'),
        ('Perímetro', '¿Decido qué longitudes sumar para cercar un terreno?'),
        ('Área', '¿Calculo la superficie de una figura compuesta separándola en figuras simples?'),
    ],
    2: [
        ('Racionales', '¿Respeto el orden de las operaciones al combinar fracciones?'),
        ('Números reales', '¿Ubico entre dos enteros una raíz como la de cinco?'),
        ('Lenguaje algebraico', '¿Expreso con una variable una cantidad que cambia?'),
        ('Polinomios', '¿Agrupo términos semejantes al sumar dos polinomios?'),
        ('Distribución', '¿Multiplico un monomio por cada término de un paréntesis?'),
        ('Ecuaciones', '¿Compruebo una solución de primer grado sustituyéndola en la igualdad?'),
        ('Pitágoras', '¿Elijo la hipotenusa antes de aplicar el teorema de Pitágoras?'),
        ('Trigonometría', '¿Identifico el cateto opuesto a un ángulo señalado?'),
        ('Volumen', '¿Calculo la capacidad de una caja a partir de sus dimensiones?'),
    ],
    3: [
        ('Modelización', '¿Traduzco un problema cotidiano a una ecuación lineal?'),
        ('Productos notables', '¿Reconozco el término central al desarrollar el cuadrado de un binomio?'),
        ('Factor común', '¿Extraigo el factor que comparten los términos de una expresión?'),
        ('Factorización', '¿Verifico una factorización multiplicando sus factores?'),
        ('Fracciones algebraicas', '¿Identifico qué valores anulan el denominador?'),
        ('Suma algebraica', '¿Encuentro un denominador común al sumar fracciones algebraicas?'),
        ('Exponentes', '¿Aplico las propiedades de las potencias al simplificar una expresión?'),
        ('Radicales', '¿Extraigo un cuadrado perfecto del interior de una raíz?'),
        ('Cuadráticas', '¿Compruebo las raíces reales de una ecuación cuadrática?'),
    ],
    4: [
        ('Ecuaciones lineales', '¿Despejo la incógnita aplicando la misma operación en ambos miembros?'),
        ('Sistemas', '¿Elijo entre sustitución y reducción al resolver un sistema?'),
        ('Complejos', '¿Separo las partes real e imaginaria al sumar dos complejos?'),
        ('Cuadráticas', '¿Relaciono las raíces de una cuadrática con los cortes de su gráfica?'),
        ('Inecuaciones', '¿Represento el conjunto solución de una desigualdad en la recta?'),
        ('Logaritmos', '¿Reescribo un logaritmo mediante una igualdad de potencias?'),
        ('Progresiones', '¿Distingo una diferencia constante de una razón constante?'),
        ('Matemática financiera', '¿Calculo el interés simple de un ahorro con tasa y plazo conocidos?'),
        ('Lógica', '¿Compruebo una proposición compuesta con una tabla de verdad?'),
    ],
    5: [
        ('Sucesiones', '¿Obtengo un término de una progresión sin escribir todos los anteriores?'),
        ('Combinatoria', '¿Decido si el orden importa antes de contar las posibilidades?'),
        ('Estadística', '¿Explico qué representa la mediana de un conjunto de datos?'),
        ('Ángulos', '¿Convierto una medida de grados a radianes?'),
        ('Triángulos rectángulos', '¿Elijo una razón trigonométrica para calcular una altura?'),
        ('Triángulos oblicuángulos', '¿Decido cuándo aplicar la ley de los senos según los datos?'),
        ('Identidades', '¿Uso una identidad conocida para transformar una expresión trigonométrica?'),
        ('Ecuaciones trigonométricas', '¿Localizo las soluciones en el intervalo que pide el ejercicio?'),
        ('Geometría analítica', '¿Calculo la distancia entre dos puntos dados en el plano?'),
    ],
    6: [
        ('Recta', '¿Interpreto cuánto cambia la altura de una recta por cada unidad horizontal?'),
        ('Circunferencia', '¿Identifico el centro y el radio en su ecuación canónica?'),
        ('Parábola', '¿Ubico el vértice de una parábola a partir de su ecuación?'),
        ('Elipse', '¿Distingo el semieje mayor del menor en una representación?'),
        ('Hipérbola', '¿Determino la dirección de apertura a partir de la ecuación?'),
        ('Conjuntos', '¿Represento la intersección de dos conjuntos con un diagrama de Venn?'),
        ('Álgebra', '¿Justifico las restricciones de una expresión antes de simplificarla?'),
        ('Trigonometría', '¿Verifico si una solución satisface la ecuación trigonométrica original?'),
        ('Binomio de Newton', '¿Determino el coeficiente de un término del desarrollo binomial?'),
    ],
}

ESCALA = ('Siempre', 'Casi siempre', 'A veces', 'Casi nunca', 'Nunca')


def preguntas(grado):
    return [(f'P{i}', tema, pregunta) for i, (tema, pregunta) in enumerate(BANCO[grado], 1)]
