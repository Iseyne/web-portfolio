const board = document.querySelector(".board");
const layer = document.querySelector(".board__words");
const form = document.querySelector("#word-form");
const count = document.querySelector("#word-count");
const connection = document.querySelector("#connection");
const status = document.querySelector("#word-status");
const text = form?.elements.word;
const angle = form?.elements.angle;
const fontSize = form?.elements.font_size;
const textColor = form?.elements.text_color;
const backgroundColor = form?.elements.background_color;
const backgroundToggle = document.querySelector("#toggle-background");
const edit = document.querySelector("#edit-word");
const save = document.querySelector("#save-word");
const cancel = document.querySelector("#cancel-word");
const fields = form?.querySelector("fieldset");
const angleValue = document.querySelector("#angle-value");
const sizeValue = document.querySelector("#size-value");
const draftSticker = document.querySelector("#draft");
const author = document.querySelector("#word-author");
const wordError = document.querySelector("#word-error");
const labels = new Map();

let words = [];
let savedWord = null;
let draft = null;
let initialized = false;
let saving = false;
let refreshNumber = 0;
let drag = null;

function draw(sticker, word) {
  sticker.textContent = word.text;
  sticker.style.left = `${word.x}%`;
  sticker.style.top = `${word.y}%`;
  sticker.style.setProperty("--angle", `${word.angle}deg`);
  sticker.style.setProperty("--font-size", word.font_size);
  sticker.style.setProperty("--text-color", word.text_color);
  sticker.style.setProperty("--sticker-color", word.background_color ?? "transparent");
  sticker.classList.toggle("sticker--transparent", word.background_color === null);
}

function drawDraft() {
  draw(draftSticker, draft);
  draftSticker.hidden = !draft.text;
  angleValue.textContent = `${draft.angle}°`;
  sizeValue.textContent = draft.font_size;
  const transparent = draft.background_color === null;
  backgroundToggle.setAttribute("aria-pressed", String(transparent));
  backgroundColor.disabled = transparent;
}

function hideAuthor() {
  if (author.matches(":popover-open")) author.hidePopover();
}

function showAuthors(sticker, event) {
  const hits = event.detail === 0 ? [sticker] : document
    .elementsFromPoint(event.clientX, event.clientY)
    .filter((element) => element.classList.contains("sticker--saved") && layer.contains(element));

  if (hits.length > 1) {
    const list = document.createElement("ul");
    for (const hit of hits) {
      const item = document.createElement("li");
      item.textContent = `${hit.textContent} — ${hit.dataset.nickname}`;
      list.append(item);
    }
    author.replaceChildren("Слова в этой точке", list);
  } else {
    author.textContent = `Автор: ${sticker.dataset.nickname}`;
  }
  if (!author.matches(":popover-open")) author.showPopover();

  const anchor = sticker.getBoundingClientRect();
  const popup = author.getBoundingClientRect();
  const edge = 8;
  const centered = anchor.left + (anchor.width - popup.width) / 2;
  const above = anchor.top - popup.height - edge;
  const top = above >= edge ? above : anchor.bottom + edge;
  author.style.left = `${Math.max(edge, Math.min(centered, window.innerWidth - popup.width - edge))}px`;
  author.style.top = `${Math.max(edge, Math.min(top, window.innerHeight - popup.height - edge))}px`;
}

function paint() {
  const visible = new Set();
  for (const word of words) {
    if (word.mine && draft) continue;
    visible.add(word.id);
    let sticker = labels.get(word.id);
    if (!sticker) {
      sticker = document.createElement("button");
      sticker.type = "button";
      sticker.className = "sticker sticker--saved";
      sticker.addEventListener("click", (event) => showAuthors(sticker, event));
      layer.append(sticker);
      labels.set(word.id, sticker);
    }
    sticker.dataset.nickname = word.nickname;
    sticker.setAttribute("aria-label", `${word.text} — показать автора`);
    draw(sticker, word);
  }
  for (const [id, sticker] of labels) {
    if (visible.has(id)) continue;
    sticker.remove();
    labels.delete(id);
  }
  count.textContent = words.length;
}

function startEditing() {
  hideAuthor();
  draft = savedWord ? { ...savedWord } : {
    text: "",
    x: 50,
    y: 50,
    angle: 0,
    font_size: Number(fontSize.defaultValue),
    text_color: textColor.defaultValue,
    background_color: backgroundColor.defaultValue,
  };
  text.value = draft.text;
  angle.value = draft.angle;
  fontSize.value = draft.font_size;
  textColor.value = draft.text_color;
  backgroundColor.value = draft.background_color ?? backgroundColor.defaultValue;
  text.removeAttribute("aria-invalid");
  save.textContent = savedWord ? "Сохранить изменения" : "Оставить слово";
  cancel.hidden = !savedWord;
  edit.hidden = true;
  form.hidden = false;
  fields.disabled = false;
  status.textContent = "";
  drawDraft();
  paint();
}

function endEditing() {
  draft = null;
  form.hidden = true;
  draftSticker.hidden = true;
  edit.hidden = false;
  paint();
  edit.focus({ preventScroll: true });
}

async function refreshBoard() {
  if (saving) return;
  const current = ++refreshNumber;
  try {
    const response = await fetch(board.dataset.wordsUrl);
    if (!response.ok) throw new Error();
    const latest = await response.json();
    if (current !== refreshNumber) return;

    words = latest;
    savedWord = words.find((word) => word.mine) ?? null;
    if (form && !initialized) {
      initialized = true;
      if (savedWord) edit.hidden = false;
      else startEditing();
    }
    paint();
    connection.textContent = "Обновляется автоматически";
  } catch {
    if (current === refreshNumber) connection.textContent = "Связь потеряна. Повторяем…";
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

window.addEventListener("scroll", hideAuthor, { passive: true });
window.addEventListener("resize", hideAuthor);

if (form) {
  edit.addEventListener("click", () => {
    startEditing();
    text.focus();
  });
  cancel.addEventListener("click", () => {
    status.textContent = "";
    endEditing();
  });
  wordError.addEventListener("close", () => text.focus());
  text.addEventListener("input", () => text.removeAttribute("aria-invalid"));

  form.addEventListener("input", () => {
    draft.text = text.value.replace(/^\p{White_Space}+|\p{White_Space}+$/gu, "").normalize("NFC");
    draft.angle = Number(angle.value);
    draft.font_size = Number(fontSize.value);
    draft.text_color = textColor.value;
    if (draft.background_color !== null) draft.background_color = backgroundColor.value;
    drawDraft();
  });

  backgroundToggle.addEventListener("click", () => {
    draft.background_color = draft.background_color === null ? backgroundColor.value : null;
    drawDraft();
  });

  board.addEventListener("click", (event) => {
    if (!draft?.text || saving || event.target.closest(".sticker")) return;
    const point = position(event);
    draft.x = clamp(point.x);
    draft.y = clamp(point.y);
    drawDraft();
  });

  draftSticker.addEventListener("pointerdown", (event) => {
    if (saving || drag || event.button !== 0) return;
    const point = position(event);
    drag = { id: event.pointerId, x: draft.x - point.x, y: draft.y - point.y };
    draftSticker.setPointerCapture(event.pointerId);
  });

  draftSticker.addEventListener("pointermove", (event) => {
    if (!draft || saving || drag?.id !== event.pointerId) return;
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
    draft.x = clamp(draft.x + offset[0]);
    draft.y = clamp(draft.y + offset[1]);
    drawDraft();
  });

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!draft || saving) return;
    if (!/^[^\p{White_Space}\p{C}]{1,24}$/u.test(draft.text)) {
      text.setAttribute("aria-invalid", "true");
      wordError.showModal();
      return;
    }

    saving = true;
    refreshNumber += 1;
    fields.disabled = true;
    status.textContent = "Сохраняем…";
    try {
      const response = await fetch(form.dataset.saveUrl, {
        method: "PUT",
        headers: {
          "Content-Type": "application/json",
          "X-CSRF-Token": form.dataset.csrf,
        },
        body: JSON.stringify({ ...draft, publish_login: form.hasAttribute("data-publish-login") }),
      });
      const result = await response.json().catch(() => null);
      if (!response.ok || !result) {
        status.textContent = result?.error || "Не удалось сохранить слово. Попробуй ещё раз.";
        return;
      }

      const index = words.findIndex((word) => word.id === result.id);
      if (index === -1) words.push(result);
      else words[index] = result;
      savedWord = result;
      status.textContent = "Слово сохранено и видно всем.";
      endEditing();
    } catch {
      status.textContent = "Не удалось сохранить слово. Попробуй ещё раз.";
    } finally {
      saving = false;
      fields.disabled = false;
    }
  });
}

async function poll() {
  await refreshBoard();
  window.setTimeout(poll, 2500);
}

poll();
