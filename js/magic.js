const board = document.querySelector(".board");
const layer = document.querySelector(".board__words");
const form = document.querySelector("#word-form");
const count = document.querySelector("#word-count");
const connection = document.querySelector("#connection");
const status = document.querySelector("#word-status");
const text = form?.elements.word;
const angle = form?.elements.angle;
const save = form?.querySelector("button");
const fields = form?.querySelector("fieldset");
const angleValue = document.querySelector("#angle-value");
const draftSticker = document.querySelector("#draft");
const labels = new Map();

let draft = { text: "", x: 50, y: 50, angle: 0 };
let initialized = false;
let saving = false;
let dirty = false;
let revision = 0;
let drag = null;

function draw(sticker, word) {
  sticker.style.left = `${word.x}%`;
  sticker.style.top = `${word.y}%`;
  sticker.style.setProperty("--angle", `${word.angle}deg`);
}

function drawDraft() {
  draw(draftSticker, draft);
  draftSticker.textContent = draft.text;
  draftSticker.hidden = !draft.text;
  angle.value = draft.angle;
  angleValue.textContent = `${draft.angle}°`;
}

function paint(words) {
  const others = new Set();
  for (const word of words) {
    if (word.mine && form) continue;
    others.add(word.id);
    let sticker = labels.get(word.id);
    if (!sticker) {
      sticker = document.createElement("span");
      sticker.className = "sticker";
      sticker.dataset.color = parseInt(word.id.slice(0, 2), 16) % 4;
      layer.append(sticker);
      labels.set(word.id, sticker);
    }
    sticker.textContent = word.text;
    draw(sticker, word);
  }
  for (const [id, sticker] of labels) {
    if (others.has(id)) continue;
    sticker.remove();
    labels.delete(id);
  }
  count.textContent = words.length;
}

async function refreshBoard() {
  if (saving) return;
  const before = revision;
  try {
    const response = await fetch(board.dataset.wordsUrl);
    if (!response.ok) throw new Error();
    const words = await response.json();
    if (before !== revision) return;

    paint(words);
    if (form && !dirty) {
      const mine = words.find((word) => word.mine);
      if (mine) {
        draft = mine;
        text.value = mine.text;
        save.textContent = "Сохранить изменения";
      }
      initialized = true;
      fields.disabled = false;
      drawDraft();
    }
    connection.textContent = "Обновляется автоматически";
  } catch {
    connection.textContent = "Связь потеряна. Повторяем…";
  }
}

function clamp(value) {
  return Math.min(100, Math.max(0, value));
}

function position(event) {
  const rect = board.getBoundingClientRect();
  return {
    x: (event.clientX - rect.left) / rect.width * 100,
    y: (event.clientY - rect.top) / rect.height * 100,
  };
}

if (form) {
  text.addEventListener("input", () => {
    dirty = true;
    draft.text = text.value.trim();
    drawDraft();
  });

  angle.addEventListener("input", () => {
    dirty = true;
    draft.angle = Number(angle.value);
    drawDraft();
  });

  board.addEventListener("pointerdown", (event) => {
    if (!draft.text || saving || drag || event.button !== 0) return;
    dirty = true;
    const point = position(event);
    if (event.target !== draftSticker) {
      draft.x = clamp(point.x);
      draft.y = clamp(point.y);
      drawDraft();
      return;
    }
    drag = { id: event.pointerId, x: draft.x - point.x, y: draft.y - point.y };
    draftSticker.setPointerCapture(event.pointerId);
  });

  draftSticker.addEventListener("pointermove", (event) => {
    if (drag?.id !== event.pointerId) return;
    const point = position(event);
    draft.x = clamp(point.x + drag.x);
    draft.y = clamp(point.y + drag.y);
    drawDraft();
  });

  draftSticker.addEventListener("lostpointercapture", () => { drag = null; });
  draftSticker.addEventListener("keydown", (event) => {
    const offsets = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] };
    const offset = offsets[event.key];
    if (!offset || saving) return;
    event.preventDefault();
    dirty = true;
    draft.x = clamp(draft.x + offset[0]);
    draft.y = clamp(draft.y + offset[1]);
    drawDraft();
  });

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (saving || !initialized) return;
    if (!/^\S{1,24}$/u.test(draft.text)) {
      status.textContent = "Введи одно слово до 24 символов без пробелов.";
      text.focus();
      return;
    }

    saving = true;
    revision += 1;
    fields.disabled = true;
    status.textContent = "Сохраняем…";
    try {
      const response = await fetch(form.dataset.saveUrl, {
        method: "PUT",
        headers: {
          "Content-Type": "application/json",
          "X-CSRF-Token": form.dataset.csrf,
        },
        body: JSON.stringify(draft),
      });
      if (!response.ok) {
        const result = await response.json().catch(() => null);
        status.textContent = result?.error || "Не удалось сохранить слово. Попробуй ещё раз.";
        return;
      }
      const result = await response.json();
      draft = result;
      dirty = false;
      drawDraft();
      save.textContent = "Сохранить изменения";
      status.textContent = "Слово сохранено и видно всем.";
    } catch {
      status.textContent = "Не удалось сохранить слово. Попробуй ещё раз.";
    } finally {
      saving = false;
      fields.disabled = false;
      await refreshBoard();
    }
  });
}

async function poll() {
  await refreshBoard();
  window.setTimeout(poll, 2500);
}

poll();
