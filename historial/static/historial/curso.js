document.querySelectorAll('[data-descargar-planilla]').forEach((enlace) => {
  enlace.addEventListener('click', (evento) => {
    const formulario = document.getElementById('form-carga');
    if (!formulario) return;
    const destino = new URL(enlace.href, window.location.href);
    for (const nombre of ['colegio', 'gestion', 'grado', 'paralelo', 'trimestre']) {
      const campo = formulario.elements.namedItem(nombre);
      if (!campo.reportValidity()) {
        evento.preventDefault();
        return;
      }
      destino.searchParams.set(nombre, campo.value);
    }
    enlace.href = destino.toString();
  });
});
