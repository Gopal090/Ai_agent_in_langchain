"use strict";

const $ = (id) => document.getElementById(id);

const state = {
  history: [],      // [{role: "user"|"assistant", content}]
  running: false,
  controller: null, // AbortController for the current request
};

// ---------- helpers ----------

function escapeHtml(s) {
  return s.replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

// Minimal, safe markdown: text is HTML-escaped first, then a small set of
// formatting (links, bold, italic, inline code, lists, headings, paragraphs) is applied.
function renderMarkdown(md) {
  const inline = (s) =>
    escapeHtml(s)
      .replace(/`([^`]+)`/g, "<code>$1</code>")
      .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>')
      .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
      .replace(/(^|[^*])\*([^*\s][^*]*)\*/g, "$1<em>$2</em>");

  const out = [];
  let list = null;
  const closeList = () => { if (list) { out.push(`</${list}>`); list = null; } };

  for (const raw of md.split(/\r?\n/)) {
    const line = raw.trim();
    const bullet = line.match(/^[-*•]\s+(.*)$/);
    const numbered = line.match(/^\d+[.)]\s+(.*)$/);
    const heading = line.match(/^#{1,6}\s+(.*)$/);
    if (bullet || numbered) {
      const tag = bullet ? "ul" : "ol";
      if (list !== tag) { closeList(); out.push(`<${tag}>`); list = tag; }
      out.push(`<li>${inline((bullet || numbered)[1])}</li>`);
    } else if (!line) {
      closeList();
    } else {
      closeList();
      out.push(heading ? `<p><strong>${inline(heading[1])}</strong></p>` : `<p>${inline(line)}</p>`);
    }
  }
  closeList();
  return out.join("");
}

function el(tag, className, html) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (html !== undefined) node.innerHTML = html;
  return node;
}

function scrollToBottom() {
  window.scrollTo({ top: document.body.scrollHeight, behavior: "smooth" });
}

// ---------- rendering ----------

const AGENT_ICON =
  '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><rect x="4" y="8" width="16" height="12" rx="3"/><path d="M12 8V4"/></svg>';

function stepLabel(name, args) {
  const arg = (k) => escapeHtml(String((args && args[k]) || ""));
  if (name === "web_search") return { icon: "WEB", text: `Searching the web for <b>“${arg("query")}”</b>` };
  if (name === "get_weather") return { icon: "WX", text: `Checking the weather in <b>${arg("city")}</b>` };
  return { icon: "fx", text: `Using <b>${escapeHtml(name)}</b>` };
}

function addUserMessage(text) {
  $("welcome").hidden = true;
  const node = el("div", "msg-user");
  node.textContent = text;
  $("messages").appendChild(node);
  scrollToBottom();
}

function addAgentMessage() {
  const wrap = el("div", "msg-agent");
  wrap.appendChild(el("div", "avatar", AGENT_ICON));
  const body = el("div", "agent-body");
  const steps = el("div", "steps");
  const thinking = el("div", "thinking", '<span class="dots"><span></span><span></span><span></span></span> Thinking…');
  body.append(steps, thinking);
  wrap.appendChild(body);
  $("messages").appendChild(wrap);
  scrollToBottom();
  return { body, steps, thinking, stepsById: {} };
}

function addStep(view, ev) {
  const { icon, text } = stepLabel(ev.name, ev.args);
  const step = el("details", `step ${ev.name}`);
  step.innerHTML =
    `<summary><span class="icon">${icon}</span><span class="label">${text}</span>` +
    `<span class="state"><span class="spinner"></span>running</span></summary>`;
  view.steps.appendChild(step);
  view.stepsById[ev.id] = step;
  scrollToBottom();
}

function finishStep(view, ev) {
  const step = view.stepsById[ev.id];
  if (!step) return;
  const failed = /^Error:/.test(ev.content);
  step.classList.add(failed ? "failed" : "done");
  step.querySelector(".state").textContent = failed ? "failed · details" : "done · details";
  const pre = el("pre");
  pre.textContent = ev.content;
  step.appendChild(pre);
}

function showAnswer(view, html, cls = "") {
  view.thinking.remove();
  const answer = el("div", `answer ${cls}`.trim(), html);
  view.body.appendChild(answer);
  scrollToBottom();
}

// ---------- streaming ----------

async function* readEvents(response) {
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let idx;
    while ((idx = buffer.indexOf("\n\n")) !== -1) {
      const chunk = buffer.slice(0, idx);
      buffer = buffer.slice(idx + 2);
      const data = chunk.split("\n").filter((l) => l.startsWith("data:")).map((l) => l.slice(5).trim()).join("");
      if (data) yield JSON.parse(data);
    }
  }
}

async function send(text) {
  text = text.trim();
  if (!text || state.running) return;

  state.history.push({ role: "user", content: text });
  addUserMessage(text);
  $("input").value = "";
  autoGrow();
  setRunning(true);

  const view = addAgentMessage();
  let answer = null;
  state.controller = new AbortController();

  try {
    const res = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ messages: state.history }),
      signal: state.controller.signal,
    });
    if (!res.ok) {
      let msg = `Request failed (${res.status})`;
      try { const d = await res.json(); if (d.detail) msg = typeof d.detail === "string" ? d.detail : JSON.stringify(d.detail); } catch {}
      throw new Error(msg);
    }
    for await (const ev of readEvents(res)) {
      if (ev.type === "tool_call") addStep(view, ev);
      else if (ev.type === "tool_result") finishStep(view, ev);
      else if (ev.type === "answer") { answer = ev.text; showAnswer(view, renderMarkdown(ev.text)); }
      else if (ev.type === "error") showAnswer(view, escapeHtml(ev.message), "error");
    }
  } catch (err) {
    if (err.name === "AbortError") showAnswer(view, "Stopped.", "stopped");
    else showAnswer(view, escapeHtml(err.message), "error");
  } finally {
    // Close any steps still marked running (stopped or failed mid-way).
    view.steps.querySelectorAll(".step:not(.done):not(.failed) .state").forEach((s) => { s.textContent = "stopped"; });
    if (view.thinking.isConnected) view.thinking.remove();
    if (answer) state.history.push({ role: "assistant", content: answer });
    else state.history.pop(); // keep history consistent: drop the unanswered question
    state.controller = null;
    setRunning(false);
    $("input").focus();
  }
}

function setRunning(running) {
  state.running = running;
  $("send").hidden = running;
  $("stop").hidden = !running;
}

function newChat() {
  if (state.controller) state.controller.abort();
  state.history = [];
  $("messages").innerHTML = "";
  $("welcome").hidden = false;
  $("input").value = "";
  autoGrow();
  $("input").focus();
}

function autoGrow() {
  const ta = $("input");
  ta.style.height = "auto";
  ta.style.height = `${Math.min(ta.scrollHeight, 180)}px`;
}

// ---------- wiring ----------

$("composer").addEventListener("submit", (e) => { e.preventDefault(); send($("input").value); });
$("input").addEventListener("input", autoGrow);
$("input").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send($("input").value); }
});
$("stop").addEventListener("click", () => state.controller && state.controller.abort());
$("new-chat").addEventListener("click", newChat);
document.querySelectorAll(".example").forEach((b) => b.addEventListener("click", () => send(b.textContent)));

fetch("/api/health")
  .then((r) => r.json())
  .then((h) => {
    // Show the provider (Groq) and the model name without its publisher prefix.
    $("model-badge").textContent = `Groq · ${h.model.split("/").pop()}`;
    $("model-badge").title = `Model: ${h.model} (served by Groq)`;
    $("model-badge").hidden = false;
    if (!h.groq_key_configured) {
      $("status-pill").textContent = "GROQ_API_KEY not set";
      $("status-pill").hidden = false;
    }
  })
  .catch(() => {});

$("input").focus();
