const state = { currentConversationId: null, selectedTraceId: null, traceEvents: [] };
const pathParts = window.location.pathname.split("/").filter(Boolean);
const userId = pathParts[0] === "u" && pathParts[1] ? decodeURIComponent(pathParts[1]) : "julio";
const apiBase = `/api/users/${encodeURIComponent(userId)}`;

const listElement = document.querySelector("#conversation-list");
const messagesElement = document.querySelector("#messages");
const titleElement = document.querySelector("#conversation-title");
const inputElement = document.querySelector("#message-input");
const sendButton = document.querySelector("#send-button");
const formElement = document.querySelector("#message-form");
const statusElement = document.querySelector("#status");
const traceButton = document.querySelector("#trace-button");
const traceDialog = document.querySelector("#trace-dialog");
const traceList = document.querySelector("#trace-list");
const traceTree = document.querySelector("#trace-tree");
const traceDetail = document.querySelector("#trace-detail");
const closeTracesButton = document.querySelector("#close-traces");
document.querySelector("#user-label").textContent = `Usuario: ${userId}`;

async function request(url, options = {}) {
  const response = await fetch(url, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!response.ok) {
    const detail = await response.json().catch(() => ({}));
    throw new Error(detail.detail || "No se pudo completar la operación");
  }
  if (response.status === 204) return null;
  return response.json();
}

function setStatus(text, busy = false) {
  statusElement.textContent = text;
  statusElement.classList.toggle("busy", busy);
}

function renderConversations(conversations) {
  listElement.innerHTML = "";
  for (const conversation of conversations) {
    const row = document.createElement("div");
    row.className = "conversation-row";

    const button = document.createElement("button");
    button.className = "conversation-item";
    button.dataset.id = conversation.id;
    button.textContent = conversation.title;
    button.addEventListener("click", () => loadConversation(conversation.id));

    const deleteButton = document.createElement("button");
    deleteButton.className = "delete-conversation";
    deleteButton.type = "button";
    deleteButton.dataset.id = conversation.id;
    deleteButton.setAttribute("aria-label", `Borrar ${conversation.title}`);
    deleteButton.title = "Borrar conversación";
    deleteButton.textContent = "×";
    deleteButton.addEventListener("click", () => deleteConversation(conversation.id));

    row.append(button, deleteButton);
    listElement.appendChild(row);
  }
}

async function deleteConversation(id) {
  if (!window.confirm("¿Borrar esta conversación? Esta acción no se puede deshacer.")) return;

  await request(`${apiBase}/conversations/${id}`, { method: "DELETE" });
  if (state.currentConversationId === id) {
    state.currentConversationId = null;
    titleElement.textContent = "Selecciona una conversación";
    inputElement.value = "";
    inputElement.disabled = true;
    sendButton.disabled = true;
    renderMessages([]);
  }
  await loadConversations();
  if (!state.currentConversationId) {
    setStatus("Conversación borrada");
  }
}

function renderMessages(messages, events = []) {
  messagesElement.innerHTML = "";
  if (!messages.length) {
    messagesElement.innerHTML = '<div class="empty-state"><h3>Conversación vacía</h3><p>Escribe el primer mensaje.</p></div>';
    return;
  }
  const eventsByInvocation = groupVisibleEvents(events);
  let turnIndex = -1;

  for (const message of messages) {
    const article = document.createElement("article");
    article.className = `message ${message.role}`;
    const role = document.createElement("span");
    role.className = "message-role";
    role.textContent = message.role === "user" ? "Tú" : "Agente";
    article.appendChild(role);
    const content = document.createElement("div");
    content.className = "message-content";
    content.innerHTML = message.content_html;
    article.appendChild(content);
    messagesElement.appendChild(article);

    if (message.role === "user") turnIndex += 1;
    if (message.role === "assistant") {
      for (const event of eventsByInvocation[turnIndex] || []) {
        messagesElement.appendChild(createExecutionEvent(event));
      }
    }
  }
  messagesElement.scrollTop = messagesElement.scrollHeight;
}

function groupVisibleEvents(events) {
  const groups = [];
  const indexes = new Map();

  for (const event of events) {
    if (!indexes.has(event.invocation_id)) {
      indexes.set(event.invocation_id, groups.length);
      groups.push([]);
    }
    if (
      event.event_type === "delegation" ||
      event.event_type === "handoff" ||
      event.event_type === "tool_completed" ||
      event.event_type === "tool_failed" ||
      event.event_type === "guardrail_decision"
    ) {
      groups[indexes.get(event.invocation_id)].push(event);
    }
  }
  return groups;
}

function createExecutionEvent(event) {
  const activity = document.createElement("div");
  activity.className = "execution-event";
  if (event.event_type === "delegation") {
    activity.textContent = `⚙ Especialista de chistes consultado · Tema: ${event.metadata.topic}`;
  } else if (event.event_type === "handoff") {
    activity.textContent =
      `↔ Handoff: ${event.metadata.from_agent} → ${event.metadata.to_agent}`;
  } else if (event.event_type === "tool_completed") {
    const tool = event.metadata.tool;
    const label = tool === "query_allanamientos"
      ? `🗃 Consulta ejecutada sobre ${event.metadata.source || "los Parquet"} · ${event.metadata.row_count} filas`
      : "🌐 Chiste aleatorio obtenido de JokeAPI";
    activity.appendChild(document.createTextNode(label));

    if (event.metadata.sql) {
      const details = document.createElement("details");
      const summary = document.createElement("summary");
      summary.textContent = "Mostrar SQL";
      const query = document.createElement("pre");
      query.textContent = event.metadata.sql;
      details.append(summary, query);
      activity.appendChild(details);
    }
  } else if (event.event_type === "guardrail_decision") {
    activity.textContent = event.metadata.allow
      ? "🛡 Guardarraíl final: respuesta permitida"
      : "🛡 Guardarraíl final: respuesta bloqueada";
  } else {
    activity.textContent = `⚠ Error en la herramienta ${event.metadata.tool || "desconocida"}`;
  }
  return activity;
}

function eventLabel(event) {
  const metadata = event.metadata || {};
  switch (event.event_type) {
    case "user_message": return "Entrada del usuario";
    case "agent_started": return `Agente iniciado · ${event.author}`;
    case "agent_completed": return `Agente completado · ${event.author}`;
    case "llm_request": return `LLM · ${metadata.agent || event.author}`;
    case "llm_response": return `Respuesta LLM · ${metadata.agent || event.author}`;
    case "handoff": return `Handoff · ${metadata.from_agent} → ${metadata.to_agent}`;
    case "delegation": return `Delegación · ${metadata.specialist}`;
    case "tool_started": return `Tool iniciada · ${metadata.tool || event.author}`;
    case "tool_completed": return `Tool completada · ${metadata.tool || event.author}`;
    case "tool_failed": return `Tool fallida · ${metadata.tool || event.author}`;
    case "guardrail_started": return "Guardarraíl final iniciado";
    case "guardrail_decision":
      return metadata.allow ? "Guardarraíl · respuesta permitida" : "Guardarraíl · respuesta bloqueada";
    case "assistant_message": return "Respuesta final";
    case "turn_completed": return "Turno completado";
    default: return event.event_type;
  }
}

function eventIcon(event) {
  if (event.event_type.startsWith("llm_")) return "◉";
  if (event.event_type.startsWith("tool_")) return "⚙";
  if (event.event_type === "handoff" || event.event_type === "delegation") return "↔";
  if (event.event_type.startsWith("guardrail")) return "🛡";
  if (event.event_type === "assistant_message") return "✓";
  return "•";
}

function addDetailSection(container, title, value) {
  if (value === undefined || value === null || value === "") return;
  const section = document.createElement("section");
  section.className = "trace-section";
  const heading = document.createElement("h4");
  heading.textContent = title;
  const pre = document.createElement("pre");
  pre.textContent = typeof value === "string" ? value : JSON.stringify(value, null, 2);
  section.append(heading, pre);
  container.appendChild(section);
}

function renderTraceDetail(event, allEvents) {
  traceDetail.innerHTML = "";
  const metadata = event.metadata || {};
  const header = document.createElement("div");
  header.className = "trace-detail-heading";
  const title = document.createElement("h3");
  title.textContent = `${eventIcon(event)} ${eventLabel(event)}`;
  const subtitle = document.createElement("span");
  const timing = event.duration_ms !== null && event.duration_ms !== undefined
    ? ` · ${Math.round(event.duration_ms)} ms`
    : "";
  subtitle.textContent = `${event.author} · ${event.status || "sin estado"} · ${event.created_at || "Sin fecha"}${timing}`;
  header.append(title, subtitle);
  traceDetail.appendChild(header);

  addDetailSection(traceDetail, "Contenido", event.content);
  addDetailSection(traceDetail, "Correlación", {
    sequence: event.sequence,
    parent_id: event.parent_id,
    span_id: event.span_id,
    status: event.status,
    duration_ms: event.duration_ms,
    finished_at: event.finished_at,
  });
  if (event.event_type === "llm_request") {
    addDetailSection(traceDetail, "System prompt", metadata.system_prompt);
    addDetailSection(traceDetail, "Prompt", metadata.prompt);
    addDetailSection(traceDetail, "Historial", metadata.history);
  } else if (event.event_type === "llm_response") {
    addDetailSection(traceDetail, "Salida del modelo", metadata.output);
    addDetailSection(traceDetail, "Modelo", metadata.model_name);
    addDetailSection(traceDetail, "Usage", metadata.usage);
  } else if (event.event_type === "guardrail_decision") {
    addDetailSection(traceDetail, "Respuesta candidata", metadata.candidate);
    addDetailSection(traceDetail, "Respuesta final", metadata.final_response);
    addDetailSection(traceDetail, "Motivo", event.content);
  } else {
    addDetailSection(traceDetail, "Metadatos", metadata);
  }

  const raw = document.createElement("details");
  raw.className = "trace-raw";
  const rawSummary = document.createElement("summary");
  rawSummary.textContent = "Ver evento JSON";
  const rawPre = document.createElement("pre");
  rawPre.textContent = JSON.stringify(event, null, 2);
  raw.append(rawSummary, rawPre);
  traceDetail.appendChild(raw);

  if (allEvents) {
    const index = allEvents.indexOf(event);
    const position = document.createElement("span");
    position.className = "trace-position";
    position.textContent = `Evento ${index + 1} de ${allEvents.length}`;
    header.appendChild(position);
  }
}

function renderTraceTree(events) {
  traceTree.innerHTML = "";
  const parentBySpan = new Map(
    events
      .filter((event) => event.span_id)
      .map((event) => [event.span_id, event.parent_id]),
  );
  const depthBySpan = new Map();
  function depthFor(event) {
    if (!event.span_id) return 0;
    if (depthBySpan.has(event.span_id)) return depthBySpan.get(event.span_id);
    let depth = 0;
    let parent = event.parent_id;
    const visited = new Set();
    while (parent && !visited.has(parent)) {
      visited.add(parent);
      depth += 1;
      parent = parentBySpan.get(parent);
    }
    depthBySpan.set(event.span_id, depth);
    return depth;
  }
  events.forEach((event, index) => {
    const item = document.createElement("button");
    item.type = "button";
    item.className = "trace-tree-item";
    item.style.setProperty("--trace-depth", depthFor(event));
    item.dataset.index = index;
    item.classList.toggle("selected", index === 0);
    const icon = document.createElement("span");
    icon.className = "trace-tree-icon";
    icon.textContent = eventIcon(event);
    const label = document.createElement("span");
    label.className = "trace-tree-label";
    label.textContent = eventLabel(event);
    const time = document.createElement("small");
    const duration = event.duration_ms !== null && event.duration_ms !== undefined
      ? ` · ${Math.round(event.duration_ms)} ms`
      : "";
    time.textContent = `${event.created_at ? event.created_at.slice(11, 19) : ""}${duration}`;
    item.append(icon, label, time);
    item.addEventListener("click", () => {
      traceTree.querySelectorAll(".trace-tree-item").forEach((node) => node.classList.remove("selected"));
      item.classList.add("selected");
      renderTraceDetail(event, events);
    });
    traceTree.appendChild(item);
  });
  if (events.length) renderTraceDetail(events[0], events);
}

async function loadTraces() {
  traceList.innerHTML = "<p>Cargando trazas…</p>";
  traceTree.hidden = true;
  traceTree.innerHTML = "";
  traceDetail.innerHTML = "";
  const placeholder = document.createElement("div");
  placeholder.className = "trace-placeholder";
  const placeholderTitle = document.createElement("strong");
  placeholderTitle.textContent = "Selecciona un turno";
  const placeholderText = document.createElement("span");
  placeholderText.textContent = "Elige una traza para inspeccionar su ejecución.";
  placeholder.append(placeholderTitle, placeholderText);
  traceDetail.appendChild(placeholder);
  const traces = await request(`${apiBase}/traces`);
  traceList.innerHTML = "";
  if (!traces.length) {
    traceList.innerHTML = "<p>No hay trazas todavía.</p>";
    traceList.appendChild(traceTree);
    return;
  }
  traces.forEach((trace) => {
    const item = document.createElement("button");
    item.type = "button";
    item.className = "trace-summary";
    const status = document.createElement("strong");
    status.textContent = trace.status;
    const date = document.createElement("span");
    date.textContent = trace.created_at || "Sin fecha";
    const input = document.createElement("small");
    input.textContent = `${trace.event_count} eventos · ${trace.input || ""}`;
    item.append(status, date, input);
    item.addEventListener("click", async () => {
      traceList.querySelectorAll(".trace-summary").forEach((node) => node.classList.remove("selected"));
      item.classList.add("selected");
      state.selectedTraceId = trace.invocation_id;
      const full = await request(`${apiBase}/traces/${trace.invocation_id}`);
      state.traceEvents = full.events;
      traceTree.hidden = false;
      renderTraceTree(full.events);
    });
    traceList.appendChild(item);
  });
  traceList.appendChild(traceTree);
}

async function loadConversations() {
  const conversations = await request(`${apiBase}/conversations`);
  renderConversations(conversations);
  if (!state.currentConversationId && conversations.length) {
    await loadConversation(conversations[0].id);
  }
}

async function loadConversation(id, events = []) {
  const conversation = await request(`${apiBase}/conversations/${id}`);
  state.currentConversationId = conversation.id;
  titleElement.textContent = conversation.title;
  inputElement.disabled = false;
  sendButton.disabled = false;
  // Los eventos del turno ya se han persistido antes de responder. Usamos la
  // colección completa para no colocar los eventos del segundo turno debajo
  // de la primera respuesta.
  renderMessages(
    conversation.messages,
    conversation.events.length ? conversation.events : events,
  );
  document.querySelectorAll(".conversation-item").forEach((item) => {
    item.classList.toggle("selected", Number(item.dataset.id) === id);
  });
}

document.querySelector("#new-conversation").addEventListener("click", async () => {
  const conversation = await request(`${apiBase}/conversations`, {
    method: "POST",
    body: JSON.stringify({ title: "Nueva conversación" }),
  });
  await loadConversations();
  await loadConversation(conversation.id);
  inputElement.focus();
});

traceButton.addEventListener("click", async () => {
  try {
    await loadTraces();
    traceDialog.showModal();
  } catch (error) {
    setStatus(error.message);
  }
});

closeTracesButton.addEventListener("click", () => traceDialog.close());

formElement.addEventListener("submit", async (event) => {
  event.preventDefault();
  const content = inputElement.value.trim();
  if (!content || !state.currentConversationId) return;

  inputElement.disabled = true;
  sendButton.disabled = true;
  setStatus("Pensando…", true);
  try {
    const response = await request(`${apiBase}/conversations/${state.currentConversationId}/messages`, {
      method: "POST",
      body: JSON.stringify({ content }),
    });
    inputElement.value = "";
    await loadConversation(state.currentConversationId, response.events);
    await loadConversations();
    setStatus("Listo");
  } catch (error) {
    setStatus(error.message);
  } finally {
    inputElement.disabled = false;
    sendButton.disabled = false;
    inputElement.focus();
  }
});

inputElement.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    formElement.requestSubmit();
  }
});

loadConversations().catch((error) => setStatus(error.message));
