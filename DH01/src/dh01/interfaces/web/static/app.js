/* Consola de demostracion de DH-01.
 *
 * Es deliberadamente delgada: no toma ninguna decision de acceso. El selector
 * de "actuar como" solo cambia la cabecera X-DH01-Subject; quien decide que
 * puede hacer ese sujeto es el servidor. Si se oculta un boton es por
 * comodidad visual, nunca como medida de seguridad: la misma operacion
 * lanzada por consola recibe la misma respuesta del servidor.
 */

const API = '/api/v1';

const estado = {
  sujeto: null,
  perfil: null,
  temas: [],
  casoSeleccionado: null,
  vistaActual: null,
};

/* ---------------------------------------------------------------- utilidades */

async function pedir(ruta, opciones = {}) {
  const cabeceras = Object.assign(
    { 'Content-Type': 'application/json' },
    opciones.headers || {}
  );
  if (estado.sujeto) cabeceras['X-DH01-Subject'] = estado.sujeto;

  const respuesta = await fetch(API + ruta, { ...opciones, headers: cabeceras });
  const texto = await respuesta.text();
  let cuerpo = null;
  try { cuerpo = texto ? JSON.parse(texto) : null; } catch (_) { cuerpo = texto; }

  if (!respuesta.ok) {
    const error = new Error((cuerpo && cuerpo.message) || 'Error en la peticion');
    error.status = respuesta.status;
    error.codigo = (cuerpo && cuerpo.error) || 'HTTP_' + respuesta.status;
    throw error;
  }
  return cuerpo;
}

function avisar(mensaje, tipo = 'ok', codigo = null) {
  const caja = document.getElementById('avisos');
  const nodo = document.createElement('div');
  nodo.className = 'aviso ' + tipo;
  nodo.textContent = mensaje;
  if (codigo) {
    const sub = document.createElement('span');
    sub.className = 'codigo';
    sub.textContent = codigo;
    nodo.appendChild(sub);
  }
  caja.prepend(nodo);
  setTimeout(() => nodo.remove(), 7000);
}

function avisarError(error) {
  avisar(error.message, 'error', `${error.codigo} · HTTP ${error.status}`);
}

function clase_estado(valor) {
  if (['IN_PROGRESS', 'ASSIGNED'].includes(valor)) return 'en-curso';
  if (['MORE_INFO', 'SUBMITTED', 'TRIAGE'].includes(valor)) return 'espera';
  if (['CANCELLED', 'REASSIGNED'].includes(valor)) return 'excepcion';
  return 'cerrado';
}

function insignia(valor) {
  return `<span class="estado ${clase_estado(valor)}">${valor}</span>`;
}

function fecha_corta(iso) {
  if (!iso) return '—';
  return new Date(iso).toLocaleString('es-CO', {
    day: '2-digit', month: '2-digit', year: '2-digit',
    hour: '2-digit', minute: '2-digit',
  });
}

function escapar(texto) {
  const d = document.createElement('div');
  d.textContent = texto == null ? '' : String(texto);
  return d.innerHTML;
}

/* ---------------------------------------------------------------- navegacion */

const VISTAS = {
  estudiante: { etiqueta: 'Mis solicitudes', roles: ['STUDENT'] },
  asesor: { etiqueta: 'Casos asignados', roles: ['ADVISOR'] },
  coordinacion: {
    etiqueta: 'Cola y asignacion',
    roles: ['ADVISING_COORDINATOR', 'PROGRAM_COORDINATOR', 'IT_SERVICES'],
  },
  historial: {
    etiqueta: 'Auditoria',
    roles: ['ADVISOR', 'ADVISING_COORDINATOR', 'IT_SERVICES'],
  },
  reportes: { etiqueta: 'Reportes', roles: ['ADVISING_COORDINATOR', 'IT_SERVICES'] },
};

function dibujar_pestanas() {
  const barra = document.getElementById('pestanas');
  barra.innerHTML = '';
  const rol = estado.perfil ? estado.perfil.role : null;
  const disponibles = Object.entries(VISTAS).filter(([, v]) => v.roles.includes(rol));

  disponibles.forEach(([clave, v]) => {
    const boton = document.createElement('button');
    boton.textContent = v.etiqueta;
    boton.setAttribute('aria-selected', String(clave === estado.vistaActual));
    boton.onclick = () => cambiar_vista(clave);
    barra.appendChild(boton);
  });

  if (!disponibles.some(([c]) => c === estado.vistaActual) && disponibles.length) {
    cambiar_vista(disponibles[0][0]);
  }
}

function cambiar_vista(clave) {
  estado.vistaActual = clave;
  document.querySelectorAll('.vista').forEach((n) => n.classList.add('oculto'));
  const nodo = document.getElementById('vista-' + clave);
  if (nodo) nodo.classList.remove('oculto');
  dibujar_pestanas();
  refrescar();
}

/* ---------------------------------------------------------------- arranque */

async function iniciar() {
  const selector = document.getElementById('selector-sujeto');
  const directorio = await fetch(API + '/directory').then((r) => r.json());

  const ROTULO = {
    STUDENT: 'Estudiante',
    ADVISOR: 'Asesor academico',
    PROGRAM_COORDINATOR: 'Coordinador de programa',
    ADVISING_COORDINATOR: 'Coordinador de asesoria',
    IT_SERVICES: 'Servicios de TI',
  };

  directorio.forEach((u) => {
    const op = document.createElement('option');
    op.value = u.subject;
    op.textContent = `${u.full_name} — ${ROTULO[u.role] || u.role}`;
    selector.appendChild(op);
  });

  selector.onchange = () => seleccionar_sujeto(selector.value);

  estado.temas = await fetch(API + '/topics').then((r) => r.json());
  const selTema = document.getElementById('nuevo-tema');
  selTema.innerHTML = '<option value="">Sin clasificar</option>';
  estado.temas.forEach((t) => {
    const op = document.createElement('option');
    op.value = t.topic_id;
    op.textContent = t.name;
    selTema.appendChild(op);
  });

  await seleccionar_sujeto(selector.value);
  conectar_formularios();
}

async function seleccionar_sujeto(sujeto) {
  estado.sujeto = sujeto;
  estado.casoSeleccionado = null;
  try {
    estado.perfil = await pedir('/me');
  } catch (error) {
    avisarError(error);
    return;
  }
  dibujar_pestanas();
  refrescar();
}

function conectar_formularios() {
  document.getElementById('btn-crear').onclick = crear_borrador;
  document.getElementById('filtro-estado').onchange = refrescar;
  document.getElementById('btn-historial').onclick = () =>
    consultar_historial(document.getElementById('historial-caso').value.trim());
}

async function refrescar() {
  if (!estado.perfil) return;
  const v = estado.vistaActual;
  try {
    if (v === 'estudiante') await refrescar_estudiante();
    if (v === 'asesor') await refrescar_asesor();
    if (v === 'coordinacion') await refrescar_coordinacion();
    if (v === 'reportes') await refrescar_reportes();
  } catch (error) {
    avisarError(error);
  }
}

/* ---------------------------------------------------------------- tablas */

function tabla_casos(casos, destino, columnas) {
  if (!casos.length) {
    destino.innerHTML = '<p class="vacio">No hay casos para mostrar.</p>';
    return;
  }
  const filas = casos.map((c) => {
    const activa = c.case_id === estado.casoSeleccionado ? ' class="activa"' : '';
    const celdas = columnas.map((col) => `<td>${col.valor(c)}</td>`).join('');
    return `<tr data-caso="${c.case_id}"${activa}>${celdas}</tr>`;
  });
  destino.innerHTML = `<table><thead><tr>${columnas
    .map((c) => `<th>${c.titulo}</th>`)
    .join('')}</tr></thead><tbody>${filas.join('')}</tbody></table>`;

  destino.querySelectorAll('tr[data-caso]').forEach((tr) => {
    tr.onclick = () => {
      estado.casoSeleccionado = tr.dataset.caso;
      refrescar();
    };
  });
}

function pintar_bandeja(destino, avisos) {
  if (!avisos.length) {
    destino.innerHTML = '<p class="vacio">Sin avisos.</p>';
    return;
  }
  destino.innerHTML = avisos
    .map(
      (n) => `<div class="entrada-lista" style="padding:10px 14px">
        <div class="meta">${n.type} · ${fecha_corta(n.created_at)}${
        n.read_at ? ' · leido' : ''
      }</div>
        <div>${escapar(n.summary)}</div>
        <div class="meta">${n.case_id}</div>
      </div>`
    )
    .join('');
}

/* ---------------------------------------------------------------- estudiante */

async function crear_borrador() {
  const titulo = document.getElementById('nuevo-titulo').value.trim();
  const detalle = document.getElementById('nuevo-detalle').value.trim();
  const tema = document.getElementById('nuevo-tema').value || null;
  try {
    const creado = await pedir('/cases', {
      method: 'POST',
      body: JSON.stringify({ title: titulo, description: detalle, topic_id: tema }),
    });
    document.getElementById('nuevo-titulo').value = '';
    document.getElementById('nuevo-detalle').value = '';
    estado.casoSeleccionado = creado.case_id;
    avisar(`Borrador ${creado.case_id} guardado.`);
    refrescar();
  } catch (error) {
    avisarError(error);
  }
}

async function refrescar_estudiante() {
  const casos = await pedir('/cases');
  tabla_casos(casos, document.getElementById('lista-estudiante'), [
    { titulo: 'Asunto', valor: (c) => escapar(c.title) },
    { titulo: 'Estado', valor: (c) => insignia(c.state) },
    { titulo: 'Creado', valor: (c) => fecha_corta(c.created_at) },
  ]);

  pintar_bandeja(
    document.getElementById('bandeja-estudiante'),
    await pedir('/notifications')
  );

  const destino = document.getElementById('detalle-estudiante');
  if (!estado.casoSeleccionado) {
    destino.innerHTML = '<p class="vacio">Seleccione una solicitud de la lista.</p>';
    return;
  }

  const caso = await pedir('/cases/' + estado.casoSeleccionado);
  const v = caso.row_version;
  const acciones = [];

  if (['SUBMITTED', 'TRIAGE', 'ASSIGNED'].includes(caso.state)) {
    acciones.push(
      `<button class="secundaria peligro" data-op="cancel" data-v="${v}">Cancelar solicitud</button>`
    );
  }

  destino.innerHTML = `
    <dl class="datos-caso">
      <div class="dato"><dt>Caso</dt><dd>${caso.case_id}</dd></div>
      <div class="dato"><dt>Estado</dt><dd>${insignia(caso.state)}</dd></div>
      <div class="dato"><dt>Asesor asignado</dt><dd>${
        caso.assigned_advisor_id || 'Sin asignar'
      }</dd></div>
      <div class="dato"><dt>Version</dt><dd>${v}</dd></div>
    </dl>
    ${caso.state === 'DRAFT' ? formulario_borrador(caso) : `<div class="campo" style="margin-top:14px">
      <label>Inquietud registrada</label>
      <div class="texto-largo">${escapar(caso.description)}</div>
    </div>`}
    <div class="campo">
      <label>Recomendaciones del asesor</label>
      ${
        caso.recommendations.length
          ? caso.recommendations
              .map(
                (r) => `<div class="entrada-lista">
                  <div class="meta">${fecha_corta(r.created_at)}</div>
                  <div>${escapar(r.content)}</div>
                </div>`
              )
              .join('')
          : '<p class="vacio" style="padding:8px 0">Aun no hay recomendaciones.</p>'
      }
    </div>
    ${intercambio_info(caso, caso.state === 'MORE_INFO' ? 'respuesta' : null)}
    <div class="reservado">
      Las notas de asesoria son de uso interno y no forman parte de esta vista.
      El servidor tampoco las entrega si se solicitan directamente por la API.
    </div>
    <div style="margin-top:14px;display:flex;gap:8px">${acciones.join('')}</div>
  `;

  destino.querySelectorAll('button[data-op]').forEach((b) => {
    b.onclick = () => cancelar_solicitud(caso.case_id, b.dataset.v);
  });
  conectar_borrador(destino, caso);
  conectar_intercambio_info(destino, caso);
}

function formulario_borrador(caso) {
  return `
    <form id="editar-borrador" style="margin-top:14px">
      <div class="campo">
        <label for="borrador-titulo">Asunto</label>
        <input id="borrador-titulo" name="title" required maxlength="160" value="${escapar(caso.title).replaceAll('"', '&quot;')}">
      </div>
      <div class="campo">
        <label for="borrador-descripcion">Inquietud</label>
        <textarea id="borrador-descripcion" name="description" required maxlength="4000">${escapar(caso.description)}</textarea>
      </div>
      <div class="campo">
        <label for="borrador-tema">Tema</label>
        <select id="borrador-tema" name="topic_id">
          <option value="">Sin clasificar</option>
          ${estado.temas.map((tema) => `<option value="${escapar(tema.topic_id).replaceAll('"', '&quot;')}"${tema.topic_id === caso.topic_id ? ' selected' : ''}>${escapar(tema.name)}</option>`).join('')}
        </select>
      </div>
      <div style="display:flex;gap:8px">
        <button class="secundaria" type="submit" value="guardar">Guardar cambios</button>
        <button class="accion" type="submit" value="enviar">Enviar solicitud</button>
      </div>
    </form>`;
}

function conectar_borrador(destino, caso) {
  const formulario = destino.querySelector('#editar-borrador');
  if (!formulario) return;
  formulario.onsubmit = async (evento) => {
    evento.preventDefault();
    const enviar = evento.submitter?.value === 'enviar';
    const datos = {
      title: formulario.elements.title.value.trim(),
      description: formulario.elements.description.value.trim(),
      topic_id: formulario.elements.topic_id.value || null,
    };
    if (!datos.title || !datos.description) {
      avisar('Ingrese el asunto y la inquietud.', 'error');
      return;
    }
    const botones = formulario.querySelectorAll('button');
    botones.forEach((boton) => { boton.disabled = true; });
    const ruta = `/cases/${caso.case_id}`;
    try {
      const hayCambios = Object.keys(datos).some((campo) => datos[campo] !== caso[campo]);
      if (hayCambios) {
        const editado = await pedir(ruta, {
          method: 'PATCH',
          headers: { 'If-Match': caso.row_version },
          body: JSON.stringify(datos),
        });
        Object.assign(caso, datos, { row_version: editado.row_version });
      }
      if (enviar) {
        const enviado = await pedir(ruta + '/submissions', {
          method: 'POST',
          headers: { 'If-Match': caso.row_version },
        });
        avisar(`Solicitud ${enviado.case_id} enviada.`);
      } else {
        avisar('Borrador guardado.');
      }
      await refrescar();
    } catch (error) {
      avisarError(error);
    } finally {
      botones.forEach((boton) => { boton.disabled = false; });
    }
  };
}

async function cancelar_solicitud(casoId, version) {
  try {
    const r = await pedir(`/cases/${casoId}/cancellations`, {
      method: 'POST',
      headers: { 'If-Match': version },
    });
    avisar(`Caso ${casoId} ahora esta en ${r.state}.`);
    refrescar();
  } catch (error) {
    avisarError(error);
  }
}

function intercambio_info(caso, modo) {
  if (!caso.info_messages.length && !modo) return '';
  const pregunta = modo === 'pregunta';
  const mensajes = caso.info_messages.map((mensaje) => `
    <div class="entrada-lista">
      <div class="meta">${mensaje.action === 'REQUEST_INFO' ? 'Pregunta del asesor' : 'Respuesta del estudiante'}
        · ${fecha_corta(mensaje.created_at)}</div>
      <div class="texto-largo">${escapar(mensaje.content)}</div>
    </div>
  `).join('');

  return `
    <section class="bloque">
      <h2>Información adicional</h2>
      <div class="cuerpo">
        ${mensajes}
        ${modo ? `<form data-info-action="${pregunta ? 'info-requests' : 'info-responses'}">
          <div class="campo">
            <label for="info-contenido">${pregunta ? 'Pregunta para el estudiante' : 'Respuesta para el asesor'}</label>
            <textarea id="info-contenido" name="content" required maxlength="4000"></textarea>
          </div>
          <button class="accion" type="submit">${pregunta ? 'Solicitar información' : 'Enviar respuesta'}</button>
        </form>` : ''}
      </div>
    </section>
  `;
}

function conectar_intercambio_info(destino, caso) {
  const formulario = destino.querySelector('form[data-info-action]');
  if (!formulario) return;
  formulario.onsubmit = async (evento) => {
    evento.preventDefault();
    const campo = formulario.elements.content;
    const content = campo.value.trim();
    if (!content) {
      avisar('Escriba un mensaje antes de enviarlo.', 'error');
      campo.focus();
      return;
    }
    const boton = formulario.querySelector('button');
    boton.disabled = true;
    try {
      const resultado = await pedir(`/cases/${caso.case_id}/${formulario.dataset.infoAction}`, {
        method: 'POST',
        headers: { 'If-Match': caso.row_version },
        body: JSON.stringify({ content }),
      });
      avisar(`Mensaje enviado. Estado ${resultado.state}.`);
      await refrescar();
    } catch (error) {
      avisarError(error);
    } finally {
      boton.disabled = false;
    }
  };
}

/* ---------------------------------------------------------------- asesor */

async function refrescar_asesor() {
  const casos = await pedir('/cases');
  tabla_casos(casos, document.getElementById('lista-asesor'), [
    { titulo: 'Asunto', valor: (c) => escapar(c.title) },
    { titulo: 'Estado', valor: (c) => insignia(c.state) },
  ]);

  pintar_bandeja(
    document.getElementById('bandeja-asesor'),
    await pedir('/notifications')
  );

  const destino = document.getElementById('detalle-asesor');
  if (!estado.casoSeleccionado) {
    destino.innerHTML = '<p class="vacio">Seleccione un caso asignado.</p>';
    return;
  }

  let caso;
  try {
    caso = await pedir('/cases/' + estado.casoSeleccionado);
  } catch (error) {
    destino.innerHTML = `<p class="vacio">No tiene acceso a este caso (${error.codigo}).</p>`;
    return;
  }

  // Las notas se piden por su propio endpoint. Si el servidor responde 403
  // se muestra el aviso en lugar del contenido: la decision no es del front.
  let notas = null;
  let notasError = null;
  try {
    notas = await pedir(`/cases/${caso.case_id}/notes`);
  } catch (error) {
    notasError = error;
  }

  const v = caso.row_version;
  const puedeDocumentar = ['ASSIGNED', 'IN_PROGRESS', 'MORE_INFO'].includes(caso.state);

  destino.innerHTML = `
    <dl class="datos-caso">
      <div class="dato"><dt>Caso</dt><dd>${caso.case_id}</dd></div>
      <div class="dato"><dt>Estado</dt><dd>${insignia(caso.state)}</dd></div>
      <div class="dato"><dt>Estudiante</dt><dd>${caso.student_id}</dd></div>
      <div class="dato"><dt>Version</dt><dd>${v}</dd></div>
    </dl>

    <div class="campo" style="margin-top:14px">
      <label>Inquietud del estudiante</label>
      <div class="texto-largo">${escapar(caso.description)}</div>
    </div>

    <div class="campo">
      <label>Contexto academico (SIS simulado)</label>
      ${
        caso.student_profile
          ? `<div class="texto-largo">Programa ${escapar(
              caso.student_profile.program_id
            )} · revision ${caso.student_profile.source_revision} · obtenido ${fecha_corta(
              caso.student_profile.fetched_at
            )}${
              caso.student_profile.stale
                ? ' · <strong>dato desactualizado, el SIS no respondio</strong>'
                : ''
            }<br>${escapar(JSON.stringify(caso.student_profile.academic_summary))}</div>`
          : '<p class="vacio" style="padding:6px 0">Sin perfil en el cache.</p>'
      }
    </div>

    <div style="display:flex;gap:8px;margin-bottom:16px;flex-wrap:wrap">
      ${
        caso.state === 'ASSIGNED'
          ? `<button class="accion" data-op="start" data-v="${v}">Iniciar atencion</button>`
          : ''
      }
    </div>

    ${intercambio_info(
      caso, caso.state === 'IN_PROGRESS' && caso.relation === 'ASSIGNED_ADVISOR' ? 'pregunta' : null
    )}
    <section class="bloque">
      <h2>Notas privadas de asesoria</h2>
      <div class="cuerpo">
        ${
          notasError
            ? `<div class="reservado">Acceso denegado por el servidor (${notasError.codigo}).</div>`
            : notas.length
            ? notas
                .map(
                  (n) => `<div class="entrada-lista nota-privada">
                    <div class="meta">${fecha_corta(n.created_at)} · ${n.note_id}</div>
                    <div>${escapar(n.content)}</div>
                  </div>`
                )
                .join('')
            : '<p class="vacio" style="padding:6px 0">Sin notas registradas.</p>'
        }
        ${
          puedeDocumentar && !notasError
            ? `<div class="campo" style="margin-top:12px">
                 <label for="nota-nueva">Nueva nota (se cifra antes de guardarse)</label>
                 <textarea id="nota-nueva" maxlength="8000"></textarea>
               </div>
               <button class="accion" id="btn-nota">Registrar nota</button>`
            : ''
        }
      </div>
    </section>

    <section class="bloque">
      <h2>Recomendaciones visibles para el estudiante</h2>
      <div class="cuerpo">
        ${
          caso.recommendations.length
            ? caso.recommendations
                .map(
                  (r) => `<div class="entrada-lista">
                    <div class="meta">${fecha_corta(r.created_at)}</div>
                    <div>${escapar(r.content)}</div>
                  </div>`
                )
                .join('')
            : '<p class="vacio" style="padding:6px 0">Sin recomendaciones.</p>'
        }
        ${
          puedeDocumentar
            ? `<div class="campo" style="margin-top:12px">
                 <label for="rec-nueva">Nueva recomendacion</label>
                 <textarea id="rec-nueva" maxlength="4000"></textarea>
               </div>
               <button class="accion" id="btn-rec">Publicar recomendacion</button>`
            : ''
        }
      </div>
    </section>

    <section class="bloque">
      <h2>Seguimiento y cierre</h2>
      <div class="cuerpo">
        ${
          caso.follow_ups.length
            ? caso.follow_ups
                .map(
                  (f) => `<div class="entrada-lista">
                    <div class="meta">${fecha_corta(f.proposed_at)} · ${f.modality} · ${f.status}</div>
                    <div>${escapar(f.note || '')}</div>
                  </div>`
                )
                .join('')
            : ''
        }
        ${
          puedeDocumentar
            ? `<div class="fila" style="margin-bottom:12px">
                 <div class="campo" style="margin-bottom:0">
                   <label for="fup-fecha">Cita propuesta</label>
                   <input type="datetime-local" id="fup-fecha">
                 </div>
                 <div class="campo angosto" style="margin-bottom:0;min-width:150px">
                   <label for="fup-modalidad">Modalidad</label>
                   <select id="fup-modalidad">
                     <option value="PRESENCIAL">Presencial</option>
                     <option value="VIRTUAL">Virtual</option>
                   </select>
                 </div>
                 <div class="angosto">
                   <button class="secundaria" id="btn-fup">Registrar cita</button>
                 </div>
               </div>`
            : ''
        }
        ${
          caso.state === 'IN_PROGRESS'
            ? `<div class="fila">
                 <div class="campo" style="margin-bottom:0">
                   <label for="cat-resolucion">Categoria de resolucion</label>
                   <select id="cat-resolucion">
                     <option value="ORIENTACION_ENTREGADA">Orientacion entregada</option>
                     <option value="DERIVADO_A_OTRA_UNIDAD">Derivado a otra unidad</option>
                     <option value="SIN_RESPUESTA_DEL_ESTUDIANTE">Sin respuesta del estudiante</option>
                     <option value="FUERA_DE_ALCANCE">Fuera de alcance</option>
                   </select>
                 </div>
                 <div class="angosto">
                   <button class="accion" data-op="resolve" data-v="${v}">Marcar resuelto</button>
                 </div>
               </div>`
            : ''
        }
        ${
          ['ASSIGNED', 'IN_PROGRESS'].includes(caso.state)
            ? formulario_remision(v)
            : ''
        }
      </div>
    </section>
  `;

  destino.querySelectorAll('button[data-op]').forEach((b) => {
    b.onclick = () => accion_asesor(b.dataset.op, caso.case_id, b.dataset.v);
  });

  const btnNota = document.getElementById('btn-nota');
  if (btnNota)
    btnNota.onclick = async () => {
      try {
        await pedir(`/cases/${caso.case_id}/notes`, {
          method: 'POST',
          body: JSON.stringify({ content: document.getElementById('nota-nueva').value }),
        });
        avisar('Nota registrada y cifrada.');
        refrescar();
      } catch (error) {
        avisarError(error);
      }
    };

  const btnRec = document.getElementById('btn-rec');
  if (btnRec)
    btnRec.onclick = async () => {
      try {
        await pedir(`/cases/${caso.case_id}/recommendations`, {
          method: 'POST',
          body: JSON.stringify({ content: document.getElementById('rec-nueva').value }),
        });
        avisar('Recomendacion publicada. El estudiante ya puede verla.');
        refrescar();
      } catch (error) {
        avisarError(error);
      }
    };

  const btnFup = document.getElementById('btn-fup');
  if (btnFup)
    btnFup.onclick = async () => {
      const valor = document.getElementById('fup-fecha').value;
      if (!valor) return avisar('Indique la fecha propuesta.', 'error');
      try {
        await pedir(`/cases/${caso.case_id}/follow-ups`, {
          method: 'POST',
          body: JSON.stringify({
            proposed_at: new Date(valor).toISOString(),
            modality: document.getElementById('fup-modalidad').value,
          }),
        });
        avisar('Cita de seguimiento registrada.');
        refrescar();
      } catch (error) {
        avisarError(error);
      }
    };

  conectar_remision(caso);
  conectar_intercambio_info(destino, caso);
}

function formulario_remision(version) {
  return `<div class="campo" style="margin-top:14px">
    <label for="ref-destino">Remitir a otra unidad o asesor</label>
    <input type="text" id="ref-destino" placeholder="Ej. Bienestar Universitario">
  </div>
  <div class="campo">
    <label for="ref-nota">Nota de transferencia (obligatoria)</label>
    <textarea id="ref-nota" placeholder="Explique por que se remite el caso."></textarea>
  </div>
  <button class="secundaria" id="btn-referir" data-v="${version}">Remitir caso</button>`;
}

function conectar_remision(caso) {
  const btnRef = document.getElementById('btn-referir');
  if (btnRef)
    btnRef.onclick = async () => {
      try {
        const r = await pedir(`/cases/${caso.case_id}/referrals`, {
          method: 'POST',
          headers: { 'If-Match': btnRef.dataset.v },
          body: JSON.stringify({
            to_target: document.getElementById('ref-destino').value,
            transfer_note: document.getElementById('ref-nota').value,
          }),
        });
        avisar(`Caso remitido. Estado ${r.state}.`);
        estado.casoSeleccionado = null;
        refrescar();
      } catch (error) {
        avisarError(error);
      }
    };
}

async function accion_asesor(op, casoId, version) {
  try {
    if (op === 'start') {
      const r = await pedir(`/cases/${casoId}/start`, {
        method: 'POST',
        headers: { 'If-Match': version },
      });
      avisar(`Atencion iniciada. Estado ${r.state}.`);
    }
    if (op === 'resolve') {
      const r = await pedir(`/cases/${casoId}/resolutions`, {
        method: 'POST',
        headers: { 'If-Match': version },
        body: JSON.stringify({
          resolution_category: document.getElementById('cat-resolucion').value,
        }),
      });
      avisar(`Caso resuelto. Estado ${r.state}.`);
    }
    refrescar();
  } catch (error) {
    avisarError(error);
  }
}

/* ---------------------------------------------------------------- coordinacion */

async function refrescar_coordinacion() {
  const coordPrograma = estado.perfil.role === 'PROGRAM_COORDINATOR';
  const filtro = document.getElementById('filtro-estado').value;
  const casos = await pedir('/cases' + (filtro ? `?state=${filtro}` : ''));
  tabla_casos(casos, document.getElementById('lista-coordinacion'), [
    { titulo: 'Caso', valor: (c) => `<span class="registro">${c.case_id}</span>` },
    { titulo: 'Asunto', valor: (c) => escapar(c.title) },
    { titulo: 'Estado', valor: (c) => insignia(c.state) },
  ]);

  const tablaAsesores = document.getElementById('tabla-asesores');
  tablaAsesores.closest('section').classList.toggle('oculto', coordPrograma);
  let asesores = [];
  if (!coordPrograma) {
    try {
      asesores = await pedir('/advisors');
    } catch (error) {
      tablaAsesores.innerHTML = `<p class="vacio">Sin acceso (${error.codigo}).</p>`;
    }
  }

  if (asesores.length) {
    tablaAsesores.innerHTML = `<table><thead><tr>
        <th>Asesor</th><th>Programa</th><th>Estado</th><th style="width:88px"></th>
      </tr></thead><tbody>${asesores
        .map(
          (a) => `<tr class="sin-click">
            <td>${escapar(a.full_name)}</td>
            <td>${a.program_id || '—'}</td>
            <td>${
              a.available
                ? '<span class="estado en-curso">DISPONIBLE</span>'
                : '<span class="estado excepcion">NO DISPONIBLE</span>'
            }</td>
            <td style="text-align:right"><button class="secundaria compacta" data-asesor="${
              a.advisor_id
            }" data-valor="${a.available ? 'false' : 'true'}">${
            a.available ? 'Ausentar' : 'Habilitar'
          }</button></td>
          </tr>`
        )
        .join('')}</tbody></table>`;

    document.querySelectorAll('button[data-asesor]').forEach((b) => {
      b.onclick = async () => {
        try {
          await pedir(`/advisors/${b.dataset.asesor}/availability`, {
            method: 'PATCH',
            body: JSON.stringify({ available: b.dataset.valor === 'true' }),
          });
          avisar('Disponibilidad actualizada.');
          refrescar();
        } catch (error) {
          avisarError(error);
        }
      };
    });
  }

  const destino = document.getElementById('detalle-coordinacion');
  if (!estado.casoSeleccionado) {
    destino.innerHTML = '<p class="vacio">Seleccione un caso de la cola.</p>';
    return;
  }

  const caso = await pedir('/cases/' + estado.casoSeleccionado);
  const v = caso.row_version;
  if (coordPrograma) {
    const puedeRemitir =
      caso.relation === 'SAME_PROGRAM' && ['ASSIGNED', 'IN_PROGRESS'].includes(caso.state);
    destino.innerHTML = `
      <dl class="datos-caso">
        <div class="dato"><dt>Caso</dt><dd>${escapar(caso.case_id)}</dd></div>
        <div class="dato"><dt>Estado</dt><dd>${insignia(caso.state)}</dd></div>
        <div class="dato"><dt>Asesor activo</dt><dd>${escapar(caso.assigned_advisor_id || 'Sin asignar')}</dd></div>
      </dl>
      <div class="campo">
        <label>Inquietud</label>
        <div class="texto-largo">${escapar(caso.description)}</div>
      </div>
      ${puedeRemitir ? formulario_remision(v) : ''}
    `;
    conectar_remision(caso);
    return;
  }

  let sugerencia = null;
  if (['TRIAGE', 'REASSIGNED'].includes(caso.state)) {
    try {
      sugerencia = (await pedir(`/cases/${caso.case_id}/routing-suggestion`)).suggestion;
    } catch (_) {
      sugerencia = null;
    }
  }

  const opcionesAsesor = asesores
    .map(
      (a) =>
        `<option value="${a.advisor_id}"${
          sugerencia && sugerencia.advisor_id === a.advisor_id ? ' selected' : ''
        }>${escapar(a.full_name)}${a.available ? '' : ' (no disponible)'}</option>`
    )
    .join('');

  destino.innerHTML = `
    <dl class="datos-caso">
      <div class="dato"><dt>Caso</dt><dd>${caso.case_id}</dd></div>
      <div class="dato"><dt>Estado</dt><dd>${insignia(caso.state)}</dd></div>
      <div class="dato"><dt>Estudiante</dt><dd>${caso.student_id}</dd></div>
      <div class="dato"><dt>Version</dt><dd>${v}</dd></div>
      <div class="dato"><dt>Asesor activo</dt><dd>${
        caso.assigned_advisor_id || 'Sin asignar'
      }</dd></div>
      <div class="dato"><dt>Politica aplicada</dt><dd>${
        caso.policy_version || '—'
      }</dd></div>
    </dl>

    <div class="campo" style="margin-top:14px">
      <label>Inquietud</label>
      <div class="texto-largo">${escapar(caso.description)}</div>
    </div>

    ${
      caso.state === 'SUBMITTED'
        ? `<div class="fila">
             <div class="campo" style="margin-bottom:0">
               <label for="tema-triage">Clasificar por tema</label>
               <select id="tema-triage">${estado.temas
                 .map((t) => `<option value="${t.topic_id}">${escapar(t.name)}</option>`)
                 .join('')}</select>
             </div>
             <div class="angosto">
               <button class="accion" data-op="triage" data-v="${v}">Clasificar</button>
             </div>
           </div>`
        : ''
    }

    ${
      ['TRIAGE', 'REASSIGNED'].includes(caso.state)
        ? `${
            sugerencia
              ? `<p class="etiqueta-rol">Sugerencia de la politica ${sugerencia.policy_version} (${sugerencia.strategy}): ${escapar(
                  sugerencia.full_name
                )}</p>`
              : '<p class="etiqueta-rol">La politica vigente no sugiere asesor; asigne manualmente.</p>'
          }
           <div class="fila">
             <div class="campo" style="margin-bottom:0">
               <label for="asesor-destino">Asignar a</label>
               <select id="asesor-destino">${opcionesAsesor}</select>
             </div>
             <div class="angosto">
               <button class="accion" data-op="assign" data-v="${v}">Asignar</button>
             </div>
           </div>`
        : ''
    }

    ${
      caso.state === 'RESOLVED' && estado.perfil.role === 'ADVISING_COORDINATOR'
        ? `<div style="display:flex;gap:8px;margin-top:8px">
             <button class="accion" data-op="close" data-v="${v}">Cerrar caso</button>
             <button class="secundaria" data-op="reopen" data-v="${v}">Reabrir caso</button>
           </div>`
        : ''
    }

    <div class="reservado" style="margin-top:16px">
      El coordinador de asesoria puede leer las notas privadas (CL-003); el
      coordinador de programa no. Esta consola no decide eso: lo resuelve el
      servidor en cada peticion.
    </div>

    <div style="margin-top:14px">
      <button class="secundaria" id="btn-ver-historial">Ver historial de este caso</button>
    </div>
  `;

  destino.querySelectorAll('button[data-op]').forEach((b) => {
    b.onclick = () => accion_coordinacion(b.dataset.op, caso.case_id, b.dataset.v);
  });

  document.getElementById('btn-ver-historial').onclick = () => {
    document.getElementById('historial-caso').value = caso.case_id;
    cambiar_vista('historial');
    consultar_historial(caso.case_id);
  };
}

async function accion_coordinacion(op, casoId, version) {
  try {
    let r;
    if (op === 'triage') {
      r = await pedir(`/cases/${casoId}/triage`, {
        method: 'POST',
        headers: { 'If-Match': version },
        body: JSON.stringify({ topic_id: document.getElementById('tema-triage').value }),
      });
    }
    if (op === 'assign') {
      r = await pedir(`/cases/${casoId}/assignments`, {
        method: 'POST',
        headers: { 'If-Match': version },
        body: JSON.stringify({
          advisor_id: document.getElementById('asesor-destino').value,
        }),
      });
    }
    if (op === 'close') {
      r = await pedir(`/cases/${casoId}/closures`, {
        method: 'POST',
        headers: { 'If-Match': version },
      });
    }
    if (op === 'reopen') {
      r = await pedir(`/cases/${casoId}/reopenings`, {
        method: 'POST',
        headers: { 'If-Match': version },
      });
    }
    avisar(`Caso ${casoId}: estado ${r.state}.`);
    refrescar();
  } catch (error) {
    avisarError(error);
  }
}

/* ---------------------------------------------------------------- historial */

async function consultar_historial(casoId) {
  const destino = document.getElementById('salida-historial');
  if (!casoId) {
    destino.innerHTML = '<p class="vacio">Indique un identificador de caso.</p>';
    return;
  }
  try {
    const eventos = await pedir(`/cases/${casoId}/history`);
    if (!eventos.length) {
      destino.innerHTML = '<p class="vacio">Sin eventos registrados.</p>';
      return;
    }
    destino.innerHTML = `<div class="registro">${eventos
      .map((e) => {
        const antes = e.before_after.before
          ? JSON.stringify(e.before_after.before)
          : '—';
        const despues = e.before_after.after
          ? JSON.stringify(e.before_after.after)
          : '—';
        return `<div class="linea">
          ${fecha_corta(e.occurred_at)} ·
          <span class="accion-aud">${e.action}</span> ·
          ${e.actor_role} ${e.actor_id}<br>
          antes ${escapar(antes)} &rarr; despues ${escapar(despues)}
        </div>`;
      })
      .join('')}</div>`;
  } catch (error) {
    destino.innerHTML = `<p class="vacio">No se pudo consultar (${error.codigo}).</p>`;
    avisarError(error);
  }
}

/* ---------------------------------------------------------------- reportes */

async function refrescar_reportes() {
  const [carga, demanda, estados, operacion] = await Promise.all([
    pedir('/reports/workload'),
    pedir('/reports/demand'),
    pedir('/reports/states'),
    pedir('/reports/operations'),
  ]);

  const formato = new Intl.NumberFormat('es-CO', { maximumFractionDigits: 2 });
  const horas = operacion.average_resolution_hours;
  document.getElementById('reporte-resolucion').innerHTML = horas === null
    ? '<p class="vacio">Sin resoluciones con fecha de envío registrada.</p>'
    : `<p><strong>${formato.format(horas)} h</strong> de media desde el envío</p>
       <p>Casos incluidos: ${formato.format(operacion.resolved_count)}</p>`;

  const dias = formato.format(operacion.overdue_after_days);
  document.getElementById('reporte-vencidos').innerHTML = `
    <p><strong>${formato.format(operacion.overdue_count)}</strong> de
       ${formato.format(operacion.active_count)} casos abiertos llevan al menos ${dias} días desde el envío sin inicio de atención.</p>
    ${operacion.overdue_cases.length ? `
      <table><thead><tr><th>Caso</th><th>Estado</th><th>Enviado</th><th>Días</th></tr></thead>
      <tbody>${operacion.overdue_cases.map((caso) => `<tr class="sin-click">
        <td>${escapar(caso.case_id)}</td><td>${insignia(caso.state)}</td>
        <td>${fecha_corta(caso.submitted_at)}</td><td>${formato.format(caso.elapsed_days)}</td>
      </tr>`).join('')}</tbody></table>` : ''}
  `;

  document.getElementById('reporte-carga').innerHTML = `<table><thead><tr>
      <th>Asesor</th><th>Disponibilidad</th><th style="text-align:right">Casos abiertos</th>
    </tr></thead><tbody>${carga
      .map(
        (a) => `<tr class="sin-click">
          <td>${escapar(a.full_name)}</td>
          <td>${a.available ? 'Disponible' : 'No disponible'}</td>
          <td style="text-align:right">${a.open_cases}</td>
        </tr>`
      )
      .join('')}</tbody></table>`;

  document.getElementById('reporte-demanda').innerHTML = `<table><thead><tr>
      <th>Tema</th><th style="text-align:right">Casos</th>
    </tr></thead><tbody>${demanda
      .map(
        (t) => `<tr class="sin-click"><td>${escapar(t.name)}</td>
          <td style="text-align:right">${t.cases}</td></tr>`
      )
      .join('')}</tbody></table>`;

  document.getElementById('reporte-estados').innerHTML = `<table><thead><tr>
      <th>Estado</th><th style="text-align:right">Casos</th>
    </tr></thead><tbody>${estados
      .map(
        (e) => `<tr class="sin-click"><td>${insignia(e.state)}</td>
          <td style="text-align:right">${e.cases}</td></tr>`
      )
      .join('')}</tbody></table>`;
}

iniciar();
