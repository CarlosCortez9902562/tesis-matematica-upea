const filtroCobertura = document.getElementById("paralelo-cobertura");

if (filtroCobertura) {
    const archivos = document.querySelectorAll("[data-cobertura-archivo]");

    function filtrarCobertura() {
        const paralelo = filtroCobertura.value;
        for (const archivo of archivos) {
            let tieneCoberturaVisible = false;
            for (const grupo of archivo.querySelectorAll("[data-paralelo]")) {
                grupo.hidden = paralelo !== "" && grupo.dataset.paralelo !== paralelo;
                tieneCoberturaVisible ||= !grupo.hidden;
            }
            archivo.hidden = !tieneCoberturaVisible;
        }
    }

    filtroCobertura.addEventListener("change", filtrarCobertura);
    filtrarCobertura();
    document.getElementById("filtro-cobertura-matematica").hidden = false;
}
