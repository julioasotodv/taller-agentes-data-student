const state = { currentConversationId: null };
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
  const eventsByInvocation = events.length ? null : groupVisibleEvents(events);
  let turnIndex = -1;
  let lastAssistantArticle = null;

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
    if (message.role === "assistant") lastAssistantArticle = article;
    if (message.role === "assistant") {
      for (const event of eventsByInvocation?.[turnIndex] || []) {
        messagesElement.appendChild(createExecutionEvent(event));
      }
    }
  }
  if (events.length && lastAssistantArticle) {
    let anchor = lastAssistantArticle;
    for (const event of events.filter(isVisibleEvent)) {
      const activity = createExecutionEvent(event);
      anchor.insertAdjacentElement("afterend", activity);
      anchor = activity;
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
      event.event_type === "tool_failed"
    ) {
      groups[indexes.get(event.invocation_id)].push(event);
    }
  }
  return groups;
}

function isVisibleEvent(event) {
  return (
    event.event_type === "delegation" ||
    event.event_type === "handoff" ||
    event.event_type === "tool_completed" ||
    event.event_type === "tool_failed"
  );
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
  } else {
    activity.textContent = `⚠ Error en la herramienta ${event.metadata.tool || "desconocida"}`;
  }
  return activity;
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
    // Los eventos ya se guardan antes de responder. Recargamos la conversación
    // para agrupar todos los eventos por el turno que los generó.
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
