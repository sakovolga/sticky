// Tile exercise: tap words to build the English sentence. The check runs in the browser;
// only the result (right / wrong) is sent to the server, to move the word's progress.
(function () {
  var data = JSON.parse(document.getElementById("ex-data").textContent);
  var bank = document.getElementById("bank");
  var line = document.getElementById("answer");
  var checkBtn = document.getElementById("check");
  var showBtn = document.getElementById("show");
  var nextBtn = document.getElementById("next");
  var buttons = document.getElementById("buttons");
  var feedback = document.getElementById("feedback");

  // Answer mode: "tiles" or "say" (the choice is remembered on this device)
  var MODE_KEY = "sticky.practiceMode";
  var modeBox = document.getElementById("mode");
  var tilesArea = document.getElementById("tiles-area");
  var sayArea = document.getElementById("say-area");
  var sayInput = document.getElementById("say-input");
  var hasModes = !!(modeBox && tilesArea && sayArea && sayInput);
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
    Array.prototype.forEach.call(modeBox.querySelectorAll("button"), function (b) {
      var on = b.getAttribute("data-mode") === mode;
      b.classList.toggle("on", on);
      if (on) b.setAttribute("aria-pressed", "true"); else b.removeAttribute("aria-pressed");
    });
    if (remember) {
      try { window.localStorage.setItem(MODE_KEY, mode); } catch (e) { /* not remembered, that is fine */ }
    }
    updateCheck();
  }

  // Words of a typed / dictated sentence: no capitals, no punctuation (dictation adds both), curly apostrophes made straight.
  function spokenWords(text) {
    return text.replace(/[\u2018\u2019]/g, "'").split(/\s+/)
      .map(function (t) { return t.replace(/[.,!?;:"\u201C\u201D()]/g, "").toLowerCase(); })
      .filter(function (t) { return t; });
  }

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

  function showResult(correct) {
    feedback.innerHTML = "";
    var title = document.createElement("p");
    title.className = "fb-title " + (correct ? "ok" : "bad");
    title.textContent = correct ? "Correct ✓" : "Not quite";
    feedback.appendChild(title);
    var sentence = document.createElement("p");
    sentence.className = "fb-sentence";
    sentence.textContent = data.english;
    feedback.appendChild(sentence);

    var info = document.createElement("p");
    info.className = "hint";
    info.textContent = "Saving...";
    feedback.appendChild(info);

    function save() {
      info.textContent = "Saving...";
      send(correct).then(function (res) {
        info.textContent = res.status === "known"
          ? "Word learned! It moved to Known."
          : "Progress: " + res.progress + "/5";
        buttons.hidden = true;
        nextBtn.hidden = false;
      }).catch(function (err) {
        if (err && err.message === "HTTP 401") {
          info.textContent = "You were signed out. Reload the page and sign in again.";
          return;
        }
        info.textContent = "Could not save the result. Check your connection and try again.";
        var retry = document.createElement("button");
        retry.type = "button";
        retry.className = "btn block ghost";
        retry.textContent = "Try again";
        retry.addEventListener("click", function () { retry.remove(); save(); });
        feedback.appendChild(retry);
      });
    }
    save();
  }

  function finish(correct) {
    if (locked) return;
    locked = true;
    // Must run right here, inside the tap on Check: iOS blocks speech that starts later (after the save request).
    if (window.speak) window.speak(data.english);
    checkBtn.disabled = true;
    showBtn.disabled = true;
    if (hasModes) {
      Array.prototype.forEach.call(modeBox.querySelectorAll("button"), function (b) { b.disabled = true; });
    }
    if (mode === "say") {
      sayInput.readOnly = true;
      sayInput.blur();                                  // close the keyboard
      sayInput.classList.add(correct ? "ok" : "bad");   // the text stays as it was, only the colour changes
    } else {
      render();
      Array.prototype.forEach.call(line.children, function (b) { b.classList.add(correct ? "ok" : "bad"); });
      Array.prototype.forEach.call(document.querySelectorAll(".tile"), function (b) { b.disabled = true; });
    }
    showResult(correct);
  }

  // Right if it matches the reference sentence or any other accepted word order.
  function isAccepted(words) {
    var given = spokenWords(words.join(" ")).join(" ");
    return data.answers.some(function (answer) { return spokenWords(answer.join(" ")).join(" ") === given; });
  }

  checkBtn.addEventListener("click", function () {
    var words = mode === "say" ? spokenWords(sayInput.value) : picked.map(function (t) { return t.text; });
    finish(isAccepted(words));
  });
  showBtn.addEventListener("click", function () { finish(false); });

  if (hasModes) {
    sayInput.addEventListener("input", updateCheck);
    modeBox.addEventListener("click", function (e) {
      var btn = e.target.closest ? e.target.closest("button[data-mode]") : null;
      if (!btn || locked) return;
      setMode(btn.getAttribute("data-mode"), true);
      if (mode === "say") sayInput.focus();             // inside the tap, so the keyboard opens
    });
    setMode(loadMode(), false);
  }

  render();
})();
