// Tile exercise: tap words to build the English sentence. The check runs in the browser;
// only the result (right / wrong) is sent to the server, to move the word's progress.
(function () {
  var data = JSON.parse(document.getElementById("ex-data").textContent);
  var bank = document.getElementById("bank");
  var line = document.getElementById("answer");
  var checkBtn = document.getElementById("check");
  var showBtn = document.getElementById("show");
  var nextBtn = document.getElementById("next");
  var retryBtn = document.getElementById("retry");

  // Answer mode: "tiles" or "say" (the choice is remembered on this device)
  var MODE_KEY = "sticky.practiceMode";
  var modeBtn = document.getElementById("mode");
  var tilesArea = document.getElementById("tiles-area");
  var sayArea = document.getElementById("say-area");
  var sayInput = document.getElementById("say-input");
  var mode = "tiles";

  var tiles = data.tiles.map(function (text, i) { return { id: i, text: text }; });
  var picked = [];     // tiles in the answer line, in order
  var locked = false;  // true after Check / Show answer

  function isPicked(tile) { return picked.indexOf(tile) !== -1; }

  function toggle(tile) {
    if (locked) return;
    if (isPicked(tile)) picked.splice(picked.indexOf(tile), 1);
    else picked.push(tile);
    render();
  }

  function makeButton(tile, inLine) {
    var b = document.createElement("button");
    b.type = "button";
    b.className = "tile";
    b.textContent = tile.text;
    b._tile = tile;
    if (inLine) attachDrag(b, tile);
    else b.addEventListener("click", function () { toggle(tile); });
    return b;
  }

  // ---- answer line: tap = take the tile back, drag = change the order ----
  var DRAG_START = 8;        // px the finger must move before a tap becomes a drag
  var suppressClickUntil = 0;

  var active = null;   // the gesture in progress: {id, startX, startY, btn, drag}

  function attachDrag(btn, tile) {
    btn.addEventListener("pointerdown", function (e) {
      suppressClickUntil = 0;   // a new touch is a new gesture: only the click right after a drag is ignored
      if (locked || active || (e.pointerType === "mouse" && e.button !== 0)) return;
      active = { id: e.pointerId, startX: e.clientX, startY: e.clientY, btn: btn, drag: null };
      // Listen on the document, not on the tile: moving a tile inside the line makes the browser
      // drop the pointer capture of that tile, and its own events would stop arriving.
      document.addEventListener("pointermove", onMove);
      document.addEventListener("pointerup", onUp);
      document.addEventListener("pointercancel", onCancel);
    });

    // click = tap (also keyboard Enter / Space)
    btn.addEventListener("click", function () {
      if (Date.now() < suppressClickUntil) return;
      toggle(tile);
    });
  }

  function stopTracking() {
    document.removeEventListener("pointermove", onMove);
    document.removeEventListener("pointerup", onUp);
    document.removeEventListener("pointercancel", onCancel);
    active = null;
  }

  function onMove(e) {
    if (!active || e.pointerId !== active.id) return;
    if (!active.drag) {
      if (Math.abs(e.clientX - active.startX) < DRAG_START && Math.abs(e.clientY - active.startY) < DRAG_START) return;
      active.drag = startDrag(active.btn, e);
    }
    moveDrag(active.drag, active.btn, e);
  }

  function onUp(e) {
    if (!active || e.pointerId !== active.id) return;
    var drag = active.drag;
    stopTracking();
    if (drag) {
      suppressClickUntil = Date.now() + 400;   // a drag must not also count as a tap
      finishDrag(drag);
    }
  }

  function onCancel(e) {
    if (!active || e.pointerId !== active.id) return;
    var drag = active.drag;
    stopTracking();
    if (drag) { drag.ghost.remove(); render(); }   // put everything back as it was
  }

  function startDrag(btn, e) {
    var rect = btn.getBoundingClientRect();
    var ghost = btn.cloneNode(true);          // the copy that follows the finger
    ghost.className = "tile ghost";
    ghost.style.width = rect.width + "px";
    ghost.style.height = rect.height + "px";
    document.body.appendChild(ghost);
    btn.classList.add("dragging");            // the original stays in the line as a faded placeholder
    return { ghost: ghost, dx: e.clientX - rect.left, dy: e.clientY - rect.top };
  }

  function moveDrag(d, btn, e) {
    d.ghost.style.left = (e.clientX - d.dx) + "px";
    d.ghost.style.top = (e.clientY - d.dy) + "px";

    var over = document.elementFromPoint(e.clientX, e.clientY);   // the ghost ignores the pointer, see CSS
    var target = over && over.closest ? over.closest("#answer .tile") : null;
    if (target && target !== btn) {
      var r = target.getBoundingClientRect();
      var after = e.clientX > r.left + r.width / 2;               // left half: before it, right half: after it
      line.insertBefore(btn, after ? target.nextSibling : target);
    } else if (!target && over === line) {
      // empty space of the line: move to the end when the finger is after the last tile
      var others = Array.prototype.filter.call(line.children, function (c) { return c !== btn; });
      var last = others[others.length - 1];
      if (!last) return;
      var lr = last.getBoundingClientRect();
      if (e.clientY > lr.bottom || (e.clientY >= lr.top && e.clientX > lr.right)) line.appendChild(btn);
    }
  }

  function finishDrag(d) {
    d.ghost.remove();
    picked = Array.prototype.map.call(line.children, function (b) { return b._tile; });
    render();
  }

  function render() {
    bank.innerHTML = "";
    line.innerHTML = "";
    tiles.forEach(function (t) { if (!isPicked(t)) bank.appendChild(makeButton(t)); });
    picked.forEach(function (t) { line.appendChild(makeButton(t, true)); });
    updateCheck();
  }

  function updateCheck() {
    if (locked) { checkBtn.disabled = true; return; }
    checkBtn.disabled = mode === "say" ? !sayInput.value.trim() : picked.length === 0;
  }

  function loadMode() {
    try { return window.localStorage.getItem(MODE_KEY) === "say" ? "say" : "tiles"; } catch (e) { return "tiles"; }
  }

  function setMode(next, remember) {
    mode = next;
    tilesArea.hidden = mode !== "tiles";
    sayArea.hidden = mode !== "say";
    // the button offers the other mode
    modeBtn.classList.toggle("is-say", mode === "say");
    modeBtn.setAttribute("aria-label", mode === "say" ? "Tiles" : "Type or dictate");
    if (remember) {
      try { window.localStorage.setItem(MODE_KEY, mode); } catch (e) { /* not remembered, that is fine */ }
    }
    updateCheck();
  }

  // Words of a typed / dictated sentence: no punctuation (dictation adds it), curly apostrophes made straight.
  function spokenWords(text) {
    return text.replace(/[\u2018\u2019]/g, "'").split(/\s+/)
      .map(function (t) { return t.replace(/[.,!?;:"\u201C\u201D()]/g, ""); })
      .filter(function (t) { return t; });
  }
  function lower(words) { return words.map(function (w) { return w.toLowerCase(); }); }

  function send(correct) {
    return fetch("/practice/answer", {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: "word=" + encodeURIComponent(data.word) + "&correct=" + (correct ? "1" : "0")
    }).then(function (r) {
      if (!r.ok) throw new Error("HTTP " + r.status);
      return r.json();
    });
  }

  // ---- result ----
  var NEXT_DELAY = 600;   // ms: "Next" stands where "Check" was, so a double tap must not skip the result

  function setProgress(n) {
    var prog = document.querySelector(".practice .prog");
    Array.prototype.forEach.call(prog.querySelectorAll(".prog-bar i"), function (seg, i) { seg.classList.toggle("on", i < n); });
    prog.querySelector(".prog-num").textContent = n + "/5";
    prog.setAttribute("aria-label", "Progress " + n + " of 5");
    prog.title = n + "/5";
  }

  // Which given words stand in the right order (longest common subsequence). Returns {count, ok: [true, false, ...]}.
  function matchWords(given, right) {
    var n = given.length, m = right.length, t = [], ok = [], i, j;
    for (i = 0; i <= n; i++) { t.push([]); for (j = 0; j <= m; j++) t[i].push(0); }
    for (i = n - 1; i >= 0; i--) {
      for (j = m - 1; j >= 0; j--) {
        t[i][j] = given[i] === right[j] ? t[i + 1][j + 1] + 1 : Math.max(t[i + 1][j], t[i][j + 1]);
      }
    }
    i = 0; j = 0;
    while (i < n) {
      if (j < m && given[i] === right[j]) { ok.push(true); i++; j++; }
      else if (j < m && t[i][j + 1] > t[i + 1][j]) j++;
      else { ok.push(false); i++; }
    }
    return { count: t[0][0], ok: ok };
  }

  // The accepted sentence closest to the given words (the reference sentence wins a tie).
  function closest(words) {
    var best = null;
    data.answers.forEach(function (answer, i) {
      var right = lower(spokenWords(answer.join(" ")));
      var m = matchWords(words, right);
      var exact = words.length === right.length && m.count === right.length;
      if (!best || (exact && !best.exact) || (!best.exact && m.count > best.count)) {
        best = { sentence: data.sentences[i], exact: exact, count: m.count, ok: m.ok };
      }
    });
    return best;
  }

  // kind: "ok", "bad" or "shown" (Show answer)
  function showResult(kind, words, best) {
    var result = document.getElementById("result");
    result.classList.add(kind);
    document.getElementById("verdict").hidden = kind === "shown";
    document.getElementById("verdict-text").textContent = kind === "ok" ? "Correct" : "Not quite";
    document.getElementById("right-label").hidden = kind === "ok";
    document.getElementById("right").textContent = best.sentence;

    document.getElementById("given-box").hidden = kind !== "bad";
    if (kind === "bad") {
      var given = document.getElementById("given");
      words.forEach(function (w, i) {
        var el = document.createElement(best.ok[i] ? "span" : "s");   // <s> = a wrong or misplaced word
        el.textContent = w;
        given.appendChild(el);
        given.appendChild(document.createTextNode(" "));
      });
    }
    document.getElementById("ask").hidden = true;
    result.hidden = false;
    window.scrollTo(0, 0);
  }

  function save(correct) {
    var msg = document.getElementById("save-msg");
    var started = Date.now();
    msg.hidden = true;
    retryBtn.hidden = true;
    nextBtn.hidden = false;
    nextBtn.classList.add("wait");               // not tappable until the result is saved
    nextBtn.setAttribute("aria-disabled", "true");
    send(correct).then(function (res) {
      setProgress(res.progress);
      if (res.status === "known") {
        msg.textContent = "Word learned! It moved to Known.";
        msg.hidden = false;
      }
      setTimeout(function () {
        nextBtn.classList.remove("wait");
        nextBtn.removeAttribute("aria-disabled");
      }, Math.max(0, NEXT_DELAY - (Date.now() - started)));
    }).catch(function (err) {
      var signedOut = err && err.message === "HTTP 401";
      msg.textContent = signedOut
        ? "You were signed out. Reload the page and sign in again."
        : "Could not save the result. Check your connection and try again.";
      msg.hidden = false;
      nextBtn.hidden = true;
      retryBtn.hidden = signedOut;
    });
  }

  function finish(shown) {
    if (locked) return;
    locked = true;
    var words = spokenWords(mode === "say" ? sayInput.value : picked.map(function (t) { return t.text; }).join(" "));
    var best = closest(shown ? [] : lower(words));
    var correct = !shown && best.exact;
    // Must run right here, inside the tap on Check: iOS blocks speech that starts later (after the save request).
    if (window.speak) window.speak(best.sentence);
    sayInput.blur();                              // close the keyboard
    showResult(shown ? "shown" : correct ? "ok" : "bad", words, best);
    retryBtn.addEventListener("click", function () { save(correct); });
    save(correct);
  }

  nextBtn.addEventListener("click", function (e) { if (nextBtn.classList.contains("wait")) e.preventDefault(); });
  checkBtn.addEventListener("click", function () { finish(false); });
  showBtn.addEventListener("click", function () { finish(true); });

  sayInput.addEventListener("input", updateCheck);
  modeBtn.addEventListener("click", function () {
    setMode(mode === "say" ? "tiles" : "say", true);
    if (mode === "say") sayInput.focus();         // inside the tap, so the keyboard opens
  });
  setMode(loadMode(), false);

  render();
})();
