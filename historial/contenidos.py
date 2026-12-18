"""Contenidos del PDF aportado 4096.pdf, páginas impresas 42–45.

Las preguntas y orientaciones son un borrador propio para la demostración.
"""

FUENTE = 'Planes y Programas de Educación Secundaria Comunitaria Productiva, pp. 42–45 (4096.pdf aportado).'

# Código, trimestre de referencia, contenido, orientación, dos preguntas y sus claves.
CONTENIDOS = {
    4: (
        ('4-ECU', 1, 'Ecuaciones lineales', 'Resolver ecuaciones paso a paso y comprobar el resultado por sustitución.',
         (('Resuelve 3x + 5 = 20.', 'x = 5'), ('Resuelve 2x − 7 = 9.', 'x = 8'))),
        ('4-SIS', 1, 'Sistemas de ecuaciones lineales', 'Representar las incógnitas y comparar sustitución con reducción.',
         (('Resuelve x + y = 7, x − y = 1.', 'x = 4, y = 3'), ('Resuelve 2x + y = 8, x + y = 5.', 'x = 3, y = 2'))),
        ('4-COM', 1, 'Números imaginarios y complejos', 'Practicar la unidad imaginaria y agrupar partes reales e imaginarias.',
         (('Calcula i².', '−1'), ('Suma (2 + 3i) + (1 − 2i).', '3 + i'))),
        ('4-CUA', 2, 'Ecuaciones cuadráticas', 'Relacionar la factorización con las raíces y la gráfica de una parábola.',
         (('Resuelve x² − 5x + 6 = 0.', 'x = 2 o x = 3'), ('Indica el vértice de y = (x − 2)² + 1.', '(2, 1)'))),
        ('4-INE', 2, 'Desigualdades e inecuaciones', 'Representar las soluciones en la recta numérica y verificar los extremos.',
         (('Resuelve 2x + 1 < 7.', 'x < 3'), ('Resuelve x² − 1 ≥ 0.', 'x ≤ −1 o x ≥ 1'))),
        ('4-LOG', 2, 'Función exponencial y logarítmica', 'Relacionar potencias y logaritmos mediante ejemplos equivalentes.',
         (('Calcula logaritmo en base 10 de 100.', '2'), ('Resuelve 2^x = 8.', 'x = 3'))),
        ('4-PRO', 3, 'Sucesiones y progresiones', 'Identificar la diferencia o razón antes de calcular términos.',
         (('Continúa 3, 7, 11, … con un término.', '15'), ('Continúa 2, 6, 18, … con un término.', '54'))),
        ('4-FIN', 3, 'Matemática financiera', 'Distinguir capital, tasa e importe usando una situación de compra o ahorro.',
         (('Un artículo de Bs 200 tiene 15 % de descuento. ¿Precio final?', 'Bs 170'), ('Bs 500 al 4 % de interés simple durante un año. ¿Monto final?', 'Bs 520'))),
        ('4-LOGI', 3, 'Lógica proposicional', 'Construir tablas de verdad sencillas y justificar cada conectivo.',
         (('P es verdadera y Q falsa. ¿P y Q es verdadera o falsa?', 'Falsa'), ('P es falsa. ¿Cuál es el valor de su negación?', 'Verdadera'))),
    ),
    5: (
        ('5-PRO', 1, 'Progresiones y sucesiones', 'Distinguir progresión aritmética y geométrica con situaciones concretas.',
         (('Continúa 5, 8, 11, … con un término.', '14'), ('Calcula el quinto término de 2, 4, 8, …', '32'))),
        ('5-CON', 1, 'Análisis combinatorio', 'Decidir si importa el orden antes de usar permutaciones o combinaciones.',
         (('¿De cuántas formas se ordenan tres libros diferentes?', '6'), ('¿Cuántos grupos de dos se forman con cuatro personas?', '6'))),
        ('5-EST', 1, 'Estadística descriptiva', 'Organizar datos y comparar media, mediana y dispersión.',
         (('Calcula la media de 4, 6, 6 y 8.', '6'), ('Calcula la mediana de 3, 5, 7, 8 y 12.', '7'))),
        ('5-TRI', 2, 'Razones y funciones trigonométricas', 'Relacionar ángulos notables con el círculo trigonométrico.',
         (('Calcula sen(30°).', '1/2'), ('Convierte 180° a radianes.', 'π radianes'))),
        ('5-REC', 2, 'Triángulos rectángulos', 'Dibujar el triángulo e identificar catetos e hipotenusa.',
         (('Un triángulo rectángulo tiene catetos 3 y 4. ¿Hipotenusa?', '5'), ('Cateto opuesto 3 e hipotenusa 5. ¿Seno del ángulo?', '3/5'))),
        ('5-OBL', 2, 'Triángulos oblicuángulos', 'Relacionar cada lado con su ángulo opuesto al usar seno o coseno.',
         (('Dos lados miden 3 y 4 y forman 90°. Usa cosenos para hallar el tercero.', '5'), ('A = 30°, a = 5 y B = 90°. Usa senos para hallar b.', '10'))),
        ('5-IDE', 3, 'Identidades trigonométricas', 'Verificar identidades partiendo de las relaciones fundamentales.',
         (('Simplifica sen²(x) + cos²(x).', '1'), ('Expresa tan(x) usando seno y coseno cuando cos(x) ≠ 0.', 'sen(x)/cos(x)'))),
        ('5-ETR', 3, 'Ecuaciones trigonométricas', 'Ubicar las soluciones en un intervalo explícito del círculo trigonométrico.',
         (('Resuelve sen(x) = 0 en 0° ≤ x < 360°.', '0° y 180°'), ('Resuelve cos(x) = 1 en 0° ≤ x < 360°.', '0°'))),
        ('5-GEO', 3, 'Introducción a la geometría analítica', 'Representar puntos y relacionar distancia con pendiente.',
         (('Calcula la distancia entre (0, 0) y (3, 4).', '5'), ('Calcula la pendiente entre (1, 2) y (3, 6).', '2'))),
    ),
    6: (
        ('6-REC', 1, 'La línea recta', 'Relacionar pendiente, punto conocido y representación gráfica.',
         (('Escribe la recta con pendiente 2 que pasa por (0, 1).', 'y = 2x + 1'), ('Distancia entre y = 2 e y = 5.', '3'))),
        ('6-CIR', 1, 'La circunferencia', 'Reconocer centro y radio en la ecuación canónica.',
         (('Centro y radio de x² + y² = 9.', 'Centro (0, 0), radio 3'), ('Centro de (x − 2)² + (y + 1)² = 16.', '(2, −1)'))),
        ('6-PAR', 1, 'La parábola', 'Identificar vértice, eje y dirección de apertura a partir de la ecuación.',
         (('Vértice de y = (x − 1)² + 2.', '(1, 2)'), ('¿Hacia dónde abre y = −x²?', 'Hacia abajo'))),
        ('6-ELI', 2, 'La elipse', 'Distinguir semiejes y centro mediante una representación gráfica.',
         (('Semiejes de x²/9 + y²/4 = 1.', '3 y 2'), ('Centro de (x − 1)²/4 + (y + 2)² = 1.', '(1, −2)'))),
        ('6-HIP', 2, 'La hipérbola', 'Relacionar los signos de la ecuación con la orientación de las ramas.',
         (('¿Eje transversal de x²/9 − y²/4 = 1: horizontal o vertical?', 'Horizontal'), ('Centro de (x − 2)²/9 − (y − 1)²/4 = 1.', '(2, 1)'))),
        ('6-CON', 2, 'Teoría de conjuntos', 'Usar diagramas de Venn para representar unión e intersección.',
         (('A = {1, 2} y B = {2, 3}. Halla A ∩ B.', '{2}'), ('Con esos conjuntos, halla A ∪ B.', '{1, 2, 3}'))),
        ('6-ANA', 2, 'Introducción al análisis matemático', 'Relacionar cambio, derivada y acumulación con funciones sencillas.',
         (('Deriva f(x) = x².', '2x'), ('Calcula la integral indefinida de 2x.', 'x² + C'))),
        ('6-ALG', 3, 'Álgebra y trigonometría preuniversitaria', 'Revisar propiedades algebraicas y comprobar soluciones trigonométricas.',
         (('Resuelve 2^x = 16.', 'x = 4'), ('Simplifica sen²(x) + cos²(x).', '1'))),
        ('6-LAB', 3, 'Laboratorio de razonamiento matemático', 'Justificar una secuencia de movimientos y verificar cada paso.',
         (('¿Es válido el salto de caballo de (2, 2) a (3, 4)?', 'Sí'), ('¿Se puede llegar de (0, 0) a (2, 4) con dos saltos de caballo? Indica un punto intermedio.', 'Sí, pasando por (1, 2)'))),
    ),
}


def contenidos_grado(grado):
    return [
        {'codigo': codigo, 'trimestre': trimestre, 'nombre': nombre,
         'sugerencia': sugerencia, 'preguntas': preguntas}
        for codigo, trimestre, nombre, sugerencia, preguntas in CONTENIDOS.get(grado, ())
    ]


def catalogo_grado(grado):
    return {contenido['codigo']: contenido for contenido in contenidos_grado(grado)}
