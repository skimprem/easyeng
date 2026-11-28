// Курс: интерактивные упражнения урока.
// Ответы проверяет сервер; правильные ответы приходят только после проверки.
(function () {
  "use strict";

  const $ = (sel, root) => (root || document).querySelector(sel);
  const $$ = (sel, root) => Array.from((root || document).querySelectorAll(sel));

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
        fb.textContent = perfect ? "Отлично, всё верно!" : `Верно ${result.score} из ${result.total}`;
        fb.className = "feedback " + (perfect ? "good" : "");
        score.textContent = `${result.best_score}/${result.total}`;
        $("[data-show]", card).hidden = perfect;
        $("[data-retry]", card).hidden = false;
      } else if (type === "write") {
        fb.textContent = result.completed ? "Сохранено ✓" : `Сохранено. Нужно не меньше ${result.min_words} слов — сейчас ${result.words}.`;
        if (result.completed) score.textContent = "✓ выполнено";
      } else {
        btn.textContent = "✓ Выполнено";
        btn.classList.remove("btn-primary");
        score.textContent = "✓ выполнено";
      }
      card.classList.toggle("done", !!result.completed || card.classList.contains("done"));
    } catch (e) {
      fb.textContent = "Не удалось проверить — нет связи с сервером.";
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

  function say(text) {
    if (!("speechSynthesis" in window)) return;
    speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text);
    const voice = englishVoices().find((v) => /en[-_]GB/i.test(v.lang)) || englishVoices()[0];
    if (voice) u.voice = voice;
    u.lang = (voice && voice.lang) || "en-GB";
    u.rate = 0.85;
    speechSynthesis.speak(u);
  }

  async function toggleRecord(btn) {
    const card = btn.closest(".activity");
    if (btn._rec) { btn._rec.stop(); return; }
    if (!navigator.mediaDevices || !window.MediaRecorder) {
      btn.textContent = "Запись не поддерживается браузером";
      btn.disabled = true;
      return;
    }
    let stream;
    try { stream = await navigator.mediaDevices.getUserMedia({ audio: true }); }
    catch (e) { $("[data-feedback]", card).textContent = "Нет доступа к микрофону."; return; }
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
      btn.textContent = "● Записать ещё раз";
      btn.classList.remove("recording");
    };
    rec.start();
    btn._rec = rec;
    btn.textContent = "■ Остановить";
    btn.classList.add("recording");
  }

  async function addWords(btn) {
    const card = btn.closest(".activity");
    btn.disabled = true;
    try {
      const r = await post(btn.dataset.addWords);
      $("[data-words-status]", card).textContent = r.added ? `добавлено ${r.added}; всего в словарике ${r.total}` : "все слова уже в словарике";
    } catch (e) {
      $("[data-words-status]", card).textContent = "Не удалось добавить.";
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
    if (t.closest("[data-say]")) return say(t.closest("[data-say]").dataset.say);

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

    if (t.closest("[data-tts-play]")) return tts.toggle(t.closest(".tts-player"));
    if (t.closest("[data-tts-stop]")) return tts.stop();
    if (t.closest("[data-tts-transcript]")) return tts.transcript(t.closest(".tts-player"));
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

  // ---------- Аудирование: сценарий озвучивается синтезом речи ----------
  // Сценарии — свои диалоги урока (lesson.scripts); у каждого персонажа свой голос.

  const SCRIPTS = (() => { try { return JSON.parse($("#lesson-scripts").textContent); } catch (e) { return {}; } })();
  const FEMALE = /female|woman|samantha|karen|serena|moira|tessa|victoria|susan|zira|hazel|libby|sonia|jenny|aria|fiona|kate/i;
  const MALE = /\bmale\b|daniel|alex|fred|george|ryan|guy|david|mark|thomas|oliver|arthur|rishi|tom/i;

  function englishVoices() {
    if (!("speechSynthesis" in window)) return [];
    return speechSynthesis.getVoices().filter((v) => /^en[-_]/i.test(v.lang));
  }

  function pickVoices(script) {
    // Персонажам — разные голоса; «f» / «m» в script.voices подсказывает пол
    const all = englishVoices();
    const fem = all.filter((v) => FEMALE.test(v.name));
    const mal = all.filter((v) => MALE.test(v.name) && !FEMALE.test(v.name));
    const used = {};
    const map = {};
    const speakers = [...new Set(script.lines.map((l) => l[0]))];
    speakers.forEach((sp, i) => {
      const want = (script.voices || {})[sp];
      const pool = want === "f" && fem.length ? fem : want === "m" && mal.length ? mal : all;
      const k = want || "any";
      used[k] = used[k] || 0;
      const voice = pool.length ? pool[used[k] % pool.length] : null;
      used[k] += 1;
      // Если подходящих голосов мало — различаем персонажей высотой тона
      const pitch = voice && pool.length > 1 && pool !== all ? 1 : want === "f" ? 1.2 : want === "m" ? 0.8 : [1, 0.85, 1.15, 0.95][i % 4];
      map[sp] = { voice, pitch };
    });
    return map;
  }

  const tts = {
    player: null,
    idx: 0,
    playing: false,
    toggle(player) {
      if (!("speechSynthesis" in window)) {
        $("[data-tts-play]", player).textContent = "Браузер не умеет озвучивать текст";
        return;
      }
      if (this.player === player && this.playing) { this.pause(); return; }
      if (this.player !== player) { this.stop(); this.player = player; this.idx = 0; }
      this.playing = true;
      this.ui();
      this.next();
    },
    next() {
      const player = this.player;
      const script = SCRIPTS[player.dataset.script];
      if (!script || this.idx >= script.lines.length) {
        this.idx = 0; this.playing = false; this.ui(); this.mark(-1);
        return;
      }
      const voices = player._voices || (player._voices = pickVoices(script));
      const [sp, text] = script.lines[this.idx];
      const u = new SpeechSynthesisUtterance(text);
      const v = voices[sp] || {};
      if (v.voice) u.voice = v.voice;
      u.lang = (v.voice && v.voice.lang) || "en-GB";
      u.pitch = v.pitch || 1;
      u.rate = Number($("[data-tts-rate]", player).value) || 0.9;
      this.mark(this.idx);
      u.onend = () => {
        if (!this.playing || this.player !== player) return;
        this.idx += 1;
        setTimeout(() => { if (this.playing && this.player === player) this.next(); }, 350);
      };
      speechSynthesis.speak(u);
    },
    pause() { this.playing = false; speechSynthesis.cancel(); this.ui(); },
    stop() {
      this.playing = false; this.idx = 0;
      if ("speechSynthesis" in window) speechSynthesis.cancel();
      this.ui(); this.mark(-1);
    },
    ui() {
      $$(".tts-player").forEach((p) => {
        const mine = p === this.player;
        $("[data-tts-play]", p).textContent = mine && this.playing ? "❚❚ Пауза" : (mine && this.idx ? "▶ Дальше" : "▶ Слушать");
        $("[data-tts-stop]", p).hidden = !(mine && (this.playing || this.idx));
      });
    },
    transcript(player) {
      const list = $(".transcript", player);
      const script = SCRIPTS[player.dataset.script];
      if (!list.childElementCount && script) {
        script.lines.forEach(([sp, text]) => {
          const li = document.createElement("li");
          const b = document.createElement("b");
          b.textContent = sp + " ";
          li.append(b, text);
          list.appendChild(li);
        });
      }
      list.hidden = !list.hidden;
      $("[data-tts-transcript]", player).textContent = list.hidden ? "Показать текст" : "Скрыть текст";
    },
    mark(i) {
      if (!this.player) return;
      $$(".transcript li", this.player).forEach((li, j) => li.classList.toggle("current", j === i));
    },
  };
  if ("speechSynthesis" in window) {
    speechSynthesis.onvoiceschanged = () => $$(".tts-player").forEach((p) => { p._voices = null; });
  }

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
      lookupPop.append(head, document.createTextNode(" — " + (hit ? hit.translations.slice(0, 4).join("; ") : "перевод не найден")));
      if (hit) {
        const add = document.createElement("button");
        add.type = "button";
        add.className = "linklike small";
        add.textContent = data.vocab ? "✓ в словарике" : "☆ в словарик";
        add.disabled = !!data.vocab;
        add.onclick = async () => {
          await fetch(window.EE_VOCAB_ADD_URL, {
            method: "POST",
            headers: { "Content-Type": "application/json", "X-CSRFToken": ee.csrf() },
            body: JSON.stringify({ word: hit.headword, translation: hit.translations[0], form: word, context, src: "en", tgt: "ru" }),
          });
          add.textContent = "✓ в словарике";
          add.disabled = true;
        };
        lookupPop.append(document.createElement("br"), add);
      }
    } catch (err) {
      lookupPop.textContent = "Нет связи со словарём.";
    }
  }

  function lookupFromPoint(e) {
    const area = e.target.closest(".reading, .transcript");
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
    if (e.target.closest(".reading") && matchMedia("(pointer: coarse)").matches) {
      e.preventDefault();
      lookupFromPoint(e);
    }
  });

  // ---------- Can you…? — самооценка, хранится в браузере ----------
  $$("[data-cando]").forEach((box) => {
    box.checked = ee.store.get("ee-cando-" + box.dataset.cando) === "1";
    box.addEventListener("change", () => ee.store.set("ee-cando-" + box.dataset.cando, box.checked ? "1" : "0"));
  });
})();
