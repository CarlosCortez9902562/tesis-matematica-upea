from random import Random


def generar():
    from .analisis import entrenar

    rng = Random(191)
    datos = []
    for y in (2024, 2025):
        for i in range(400):
            x = rng.randint(26, 100)
            t = max(0, min(100, round(8 + 0.89 * x + rng.gauss(0, 12))))
            datos.append((y, str(y) + "-" + str(i), x, t))
    return entrenar(datos, "MUESTRA", 2025, True)


if __name__ == "__main__":
    import json
    from pathlib import Path

    Path(__file__).with_name("modelo_demo.json").write_text(
        json.dumps(generar(), indent=2), encoding="utf8"
    )
