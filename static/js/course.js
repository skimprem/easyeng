// Курс: интерактивные упражнения урока.
// Ответы проверяет сервер; правильные ответы приходят только после проверки.
(function () {
  "use strict";

  const $ = (sel, root) => (root || document).querySelector(sel);
  const $$ = (sel, root) => Array.from((root || document).querySelectorAll(sel));

  // Надписи интерфейса на языке курса (RU / EN) — из json_script на странице
  const T = (() => { try { return JSON.parse(document.getElementById("course-ui").textContent); } catch (e) { return {}; } })();
  const L = (key, vars) => String(T[key] || key).replace(/\{(\w+)\}/g, (m, k) => (vars && k in vars ? vars[k] : m));

  async function post(url, body) {
    const resp = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRFToken": ee.csrf() },
      body: JSON.stringify(body || {}),
    });
    if (!resp.ok) throw new Error("HTTP " + resp.status);
    return resp.json();
  }

  // ---------- Сбор и восстановление ответов ----------

  function collect(card) {
    const type = card.dataset.type;
    if (type === "write") return { text: $(".essay", card).value };
    const answers = {};
    $$(".item", card).forEach((item) => {
      const i = item.dataset.i;
      if (type === "gap") answers[i] = $$(".blank", item).map((b) => b.value.trim());
      else if (type === "choice") {
        const checked = $("input:checked", item);
        answers[i] = checked ? Number(checked.value) : null;
      } else if (type === "order") answers[i] = $$(".order-line .word-chip", item).map((w) => w.textContent).join(" ");
      else if (type === "match") answers[i] = $("select", item).value;
    });
    return answers;
  }

  function restore(card, saved) {
    if (!saved || typeof saved !== "object") return;
    const type = card.dataset.type;
    if (type === "write") {
      $(".essay", card).value = saved.text || "";
      updateWordCount(card);
      return;
    }
    $$(".item", card).forEach((item) => {
      const v = saved[item.dataset.i];
      if (v === undefined || v === null) return;
      if (type === "gap") $$(".blank", item).forEach((b, j) => { b.value = (v[j] || ""); });
      else if (type === "choice") { const r = $(`input[value="${Number(v)}"]`, item); if (r) r.checked = true; }
      else if (type === "match") $("select", item).value = v;
      else if (type === "order" && v) {
        const pool = $(".order-pool", item);
        String(v).split(" ").forEach((w) => {
          const chip = $$(".word-chip", pool).find((c) => c.textContent === w);
          if (chip) $(".order-line", item).appendChild(chip);
        });
      }
    });
  }

  // ---------- Проверка ----------

  function clearMarks(card) {
    $$(".ok, .bad", card).forEach((el) => el.classList.remove("ok", "bad"));
    $$(".fix", card).forEach((el) => { el.textContent = ""; });
    $("[data-show]", card) && ($("[data-show]", card).hidden = true);
  }

  function mark(card, result) {
    const type = card.dataset.type;
    card._last = result;
    $$(".item", card).forEach((item) => {
      const r = result.items[item.dataset.i];
      if (!r) return;
      if (type === "gap") {
        $$(".blank", item).forEach((b, j) => b.classList.add(r.ok[j] ? "ok" : "bad"));
      } else if (type === "choice") {
        const checked = $("input:checked", item);
        if (checked) checked.closest(".option").classList.add(r.ok ? "ok" : "bad");
      } else {
        item.classList.add(r.ok ? "ok" : "bad");
      }
    });
  }

  function showAnswers(card) {
    const result = card._last;
    if (!result) return;
    const type = card.dataset.type;
    $$(".item", card).forEach((item) => {
      const r = result.items[item.dataset.i];
      if (!r) return;
      if (type === "choice") {
        const opt = $$(".option", item)[r.correct];
        if (opt) opt.classList.add("ok");
        return;
      }
      const allOk = Array.isArray(r.ok) ? r.ok.every(Boolean) : r.ok;
      if (allOk) return;
      const fix = $(".fix", item);
      if (fix) fix.textContent = "→ " + (Array.isArray(r.correct) ? r.correct.join(" / ") : r.correct);
    });
  }

  async function check(card) {
    const btn = $("[data-do-check]", card);
    const fb = $("[data-feedback]", card);
    const type = card.dataset.type;
    clearMarks(card);
    btn.disabled = true;
    try {
      const result = await post(card.dataset.check, { answers: collect(card) });
      const score = $("[data-score]", card);
      if (result.total) {
        mark(card, result);
        const perfect = result.score === result.total;
        fb.textContent = perfect ? L("all_correct") : L("score", { score: result.score, total: result.total });
        fb.className = "feedback " + (perfect ? "good" : "");
        score.textContent = `${result.best_score}/${result.total}`;
        $("[data-show]", card).hidden = perfect;
        $("[data-retry]", card).hidden = false;
      } else if (type === "write") {
        fb.textContent = result.completed ? L("saved") : L("saved_short", { min: result.min_words, words: result.words });
        if (result.completed) score.textContent = L("done_mark");
      } else {
        btn.textContent = L("marked_done");
        btn.classList.remove("btn-primary");
        score.textContent = L("done_mark");
      }
      card.classList.toggle("done", !!result.completed || card.classList.contains("done"));
    } catch (e) {
      fb.textContent = L("offline");
    } finally {
      btn.disabled = false;
    }
  }

  function retry(card) {
    clearMarks(card);
    $$(".blank", card).forEach((b) => { b.value = ""; });
    $$("input[type=radio]", card).forEach((r) => { r.checked = false; });
    $$("select", card).forEach((s) => { s.value = ""; });
    $$(".order-item", card).forEach((item) => {
      $$(".order-line .word-chip", item).forEach((w) => $(".order-pool", item).appendChild(w));
    });
    $("[data-feedback]", card).textContent = "";
    $("[data-retry]", card).hidden = true;
    const first = $(".blank, input, select, .word-chip", card);
    if (first) first.focus();
  }

  // ---------- Прочее ----------

  function updateWordCount(card) {
    const wc = $("[data-wc]", card);
    if (wc) wc.textContent = ($(".essay", card).value.trim().match(/\S+/g) || []).length;
  }

  async function toggleRecord(btn) {
    const card = btn.closest(".activity");
    if (btn._rec) { btn._rec.stop(); return; }
    if (!navigator.mediaDevices || !window.MediaRecorder) {
      btn.textContent = L("no_recorder");
      btn.disabled = true;
      return;
    }
    let stream;
    try { stream = await navigator.mediaDevices.getUserMedia({ audio: true }); }
    catch (e) { $("[data-feedback]", card).textContent = L("no_mic"); return; }
    const chunks = [];
    const rec = new MediaRecorder(stream);
    rec.ondataavailable = (e) => chunks.push(e.data);
    rec.onstop = () => {
      stream.getTracks().forEach((t) => t.stop());
      const player = $("[data-playback]", card);
      if (player.src) URL.revokeObjectURL(player.src);
      player.src = URL.createObjectURL(new Blob(chunks, { type: rec.mimeType }));
      player.hidden = false;
      btn._rec = null;
      btn.textContent = L("record_again");
      btn.classList.remove("recording");
    };
    rec.start();
    btn._rec = rec;
    btn.textContent = L("stop");
    btn.classList.add("recording");
  }

  async function addWords(btn) {
    const card = btn.closest(".activity");
    btn.disabled = true;
    try {
      const r = await post(btn.dataset.addWords);
      $("[data-words-status]", card).textContent = r.added ? L("added_words", { added: r.added, total: r.total }) : L("all_in_vocab");
    } catch (e) {
      $("[data-words-status]", card).textContent = L("add_failed");
    } finally {
      btn.disabled = false;
    }
  }

  // ---------- Инициализация ----------

  $$(".activity").forEach((card) => {
    const saved = $("script[type='application/json']", card);
    try { restore(card, JSON.parse(saved ? saved.textContent : "{}")); } catch (e) { /* пусто */ }
  });

  document.addEventListener("click", (e) => {
    const t = e.target;
    const card = t.closest(".activity");
    if (t.closest("[data-do-check]")) return check(card);
    if (t.closest("[data-show]")) return showAnswers(card);
    if (t.closest("[data-retry]")) return retry(card);
    if (t.closest("[data-record]")) return toggleRecord(t.closest("[data-record]"));
    if (t.closest("[data-add-words]")) return addWords(t.closest("[data-add-words]"));

    const hide = t.closest(".self-test [data-hide]");
    if (hide) {
      const box = hide.closest(".activity");
      $$(".self-test [data-hide]", box).forEach((b) => b.classList.toggle("active", b === hide));
      $(".words", box).dataset.hide = hide.dataset.hide;
      $$(".word-row", box).forEach((r) => r.classList.remove("revealed"));
      $(".self-test-hint", box).hidden = !hide.dataset.hide;
      return;
    }
    const row = t.closest(".words[data-hide] .word-row");
    if (row && row.closest(".words").dataset.hide) {
      row.classList.toggle("revealed");
      return;
    }

    const tr = t.closest("[data-transcript]");
    if (tr) {
      const box = tr.closest(".media-player").querySelector(".transcript");
      box.hidden = !box.hidden;
      tr.textContent = box.hidden ? L("show_text") : L("hide_text");
      return;
    }

    const chip = t.closest(".word-chip");
    if (chip) {
      const item = chip.closest(".order-item");
      const target = chip.parentElement.classList.contains("order-pool") ? ".order-line" : ".order-pool";
      $(target, item).appendChild(chip);
      item.classList.remove("ok", "bad");
      return;
    }

    const bankWord = t.closest(".bank-word");
    if (bankWord) {
      // Слово из банка — в последнее активное (или первое пустое) поле упражнения
      const c = bankWord.closest(".activity");
      const field = (c._focused && c.contains(c._focused) ? c._focused : null) || $$(".blank", c).find((b) => !b.value);
      if (field) { field.value = bankWord.textContent; field.focus(); }
      return;
    }

    if (lookupPop && !t.closest(".lookup-pop")) lookupPop.hidden = true;
  });

  document.addEventListener("focusin", (e) => {
    if (e.target.classList.contains("blank")) e.target.closest(".activity")._focused = e.target;
  });

  document.addEventListener("keydown", (e) => {
    if (e.key !== "Enter" || !e.target.classList.contains("blank")) return;
    e.preventDefault();
    const card = e.target.closest(".activity");
    const blanks = $$(".blank", card);
    const next = blanks[blanks.indexOf(e.target) + 1];
    if (next) next.focus(); else check(card);
  });

  document.addEventListener("input", (e) => {
    if (e.target.classList.contains("essay")) updateWordCount(e.target.closest(".activity"));
  });

  // ---------- Перевод слова в текстах для чтения ----------
  const lookupPop = $(".lookup-pop");

  function wordAt(node, offset) {
    const text = node.textContent;
    let s = offset;
    let e = offset;
    while (s > 0 && /[\w'’-]/.test(text[s - 1])) s--;
    while (e < text.length && /[\w'’-]/.test(text[e])) e++;
    return text.slice(s, e).replace(/^['’-]+|['’-]+$/g, "");
  }

  function sentenceOf(el, word) {
    const text = (el.closest("p, li") || el).textContent;
    return (text.split(/(?<=[.!?])\s+/).find((x) => x.includes(word)) || "").slice(0, 300);
  }

  async function showLookup(word, x, y, context) {
    if (!lookupPop || !word || !window.EE_LOOKUP_URL) return;
    lookupPop.hidden = false;
    lookupPop.style.left = Math.max(8, Math.min(x, window.innerWidth - 290)) + "px";
    lookupPop.style.top = (y + window.scrollY + 14) + "px";
    lookupPop.textContent = word + " …";
    try {
      const resp = await fetch(window.EE_LOOKUP_URL + "?" + new URLSearchParams({ w: word, src: "en", tgt: "ru" }));
      const data = await resp.json();
      const hit = (data.results || []).find((r) => r.translations && r.translations.length);
      lookupPop.textContent = "";
      const head = document.createElement("b");
      head.textContent = hit ? hit.headword : word;
      lookupPop.append(head, document.createTextNode(" — " + (hit ? hit.translations.slice(0, 4).join("; ") : L("not_found"))));
      if (hit) {
        const add = document.createElement("button");
        add.type = "button";
        add.className = "linklike small";
        add.textContent = data.vocab ? L("vocab_in") : L("vocab_add");
        add.disabled = !!data.vocab;
        add.onclick = async () => {
          await fetch(window.EE_VOCAB_ADD_URL, {
            method: "POST",
            headers: { "Content-Type": "application/json", "X-CSRFToken": ee.csrf() },
            body: JSON.stringify({ word: hit.headword, translation: hit.translations[0], form: word, context, src: "en", tgt: "ru" }),
          });
          add.textContent = L("vocab_in");
          add.disabled = true;
        };
        lookupPop.append(document.createElement("br"), add);
      }
    } catch (err) {
      lookupPop.textContent = L("no_dict");
    }
  }

  function lookupFromPoint(e) {
    const area = e.target.closest(".course-text");
    if (!area) return;
    let node = null;
    let offset = 0;
    if (document.caretPositionFromPoint) {
      const pos = document.caretPositionFromPoint(e.clientX, e.clientY);
      if (pos) { node = pos.offsetNode; offset = pos.offset; }
    } else if (document.caretRangeFromPoint) {
      const range = document.caretRangeFromPoint(e.clientX, e.clientY);
      if (range) { node = range.startContainer; offset = range.startOffset; }
    }
    if (!node || node.nodeType !== 3) return;
    const word = wordAt(node, offset);
    if (word) showLookup(word, e.clientX, e.clientY, sentenceOf(node.parentElement, word));
  }
  document.addEventListener("dblclick", lookupFromPoint);
  document.addEventListener("contextmenu", (e) => {
    if (e.target.closest(".course-text") && matchMedia("(pointer: coarse)").matches) {
      e.preventDefault();
      lookupFromPoint(e);
    }
  });

  // Одновременно играет только одна запись
  document.addEventListener("play", (e) => {
    $$("audio, video").forEach((m) => { if (m !== e.target) m.pause(); });
  }, true);

  // ---------- Can you…? — самооценка, хранится в браузере ----------
  $$("[data-cando]").forEach((box) => {
    box.checked = ee.store.get("ee-cando-" + box.dataset.cando) === "1";
    box.addEventListener("change", () => ee.store.set("ee-cando-" + box.dataset.cando, box.checked ? "1" : "0"));
  });
})();
