// EntregaCalc: envía el formulario a POST /calcular y muestra la respuesta.
// Todo el texto se inserta con textContent, nunca como HTML.
'use strict';

const formulario = document.getElementById('formulario');
const resultado = document.getElementById('resultado');

function elemento(etiqueta, texto, clase) {
  const nodo = document.createElement(etiqueta);
  if (texto !== undefined) nodo.textContent = texto;
  if (clase) nodo.className = clase;
  return nodo;
}

function mostrar(...nodos) {
  resultado.replaceChildren(...nodos);
  resultado.hidden = false;
}

// Fecha AAAA-MM-DD en texto corto («lun 7 dic»). Se interpreta en UTC para que la zona
// horaria del navegador no mueva el día.
const formatoCorto = new Intl.DateTimeFormat('es-MX', {
  weekday: 'short', day: 'numeric', month: 'short', timeZone: 'UTC',
});
const fechaCorta = (iso) => formatoCorto.format(new Date(`${iso}T00:00:00Z`));

// v2: día por día, del siguiente al pedido hasta la entrega, cuáles cuentan y cuáles no.
function desglose(r) {
  const dias = [
    ...r.dias_habiles_contados.map((fecha, i) => ({ fecha, texto: `día hábil ${i + 1}`, clase: 'cuenta' })),
    ...r.dias_omitidos.map(({ fecha, motivo }) => ({ fecha, texto: `no cuenta (${motivo})`, clase: 'no-cuenta' })),
  ].sort((a, b) => a.fecha.localeCompare(b.fecha));
  const lista = elemento('ul', undefined, 'desglose');
  for (const dia of dias) lista.append(elemento('li', `${fechaCorta(dia.fecha)} · ${dia.texto}`, dia.clase));
  return [elemento('p', 'Días hábiles contados', 'subtitulo'), lista];
}

function mostrarResultado(r) {
  const plazo = `${r.dias} ${r.dias === 1 ? 'día' : 'días'}`;
  mostrar(
    elemento('p', 'Entrega estimada', 'tenue'),
    elemento('p', r.fecha_estimada_texto, 'fecha'),
    elemento('p', `Plazo de ${plazo}; se cuentan días ${r.tipo_de_dia}.`),
    ...desglose(r),
    elemento('p', `Zona ${r.zona} · ${r.peso_kg} kg · pedido ${r.fecha_pedido} · versión ${r.version}`, 'tenue'),
  );
}

formulario.addEventListener('submit', async (evento) => {
  evento.preventDefault();
  const datos = new FormData(formulario);
  const cuerpo = {
    zona: datos.get('zona'),
    peso_kg: Number(datos.get('peso_kg')),
    fecha_pedido: datos.get('fecha_pedido'),
  };
  mostrar(elemento('p', 'Calculando…', 'tenue'));
  try {
    const respuesta = await fetch('/calcular', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(cuerpo),
    });
    const json = await respuesta.json();
    if (!respuesta.ok) {
      mostrar(elemento('p', json.error ?? 'No se pudo calcular.', 'error'));
      return;
    }
    mostrarResultado(json);
  } catch {
    mostrar(elemento('p', 'El servidor no respondió. Intenta de nuevo.', 'error'));
  }
});
