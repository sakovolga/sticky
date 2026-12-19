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

  function attachDrag(btn, tile) {
    var pid = null, startX = 0, startY = 0, drag = null;

    btn.addEventListener("pointerdown", function (e) {
      suppressClickUntil = 0;   // a new touch is a new gesture: only the click right after a drag is ignored
      if (locked || pid !== null || (e.pointerType === "mouse" && e.button !== 0)) return;
      pid = e.pointerId; startX = e.clientX; startY = e.clientY; drag = null;
      btn.setPointerCapture(pid);   // keep getting events even when the finger leaves the tile
    });

    btn.addEventListener("pointermove", function (e) {
      if (e.pointerId !== pid) return;
      if (!drag) {
        if (Math.abs(e.clientX - startX) < DRAG_START && Math.abs(e.clientY - startY) < DRAG_START) return;
        drag = startDrag(btn, e);
      }
      moveDrag(drag, btn, e);
    });

    btn.addEventListener("pointerup", function (e) {
      if (e.pointerId !== pid) return;
      pid = null;
      if (drag) {
        suppressClickUntil = Date.now() + 400;   // a drag must not also count as a tap
        finishDrag(drag);
        drag = null;
      }
    });

    btn.addEventListener("pointercancel", function (e) {
      if (e.pointerId !== pid) return;
      pid = null;
      if (drag) { drag.ghost.remove(); drag = null; render(); }   // put everything back as it was
    });

    // click = tap (also keyboard Enter / Space)
    btn.addEventListener("click", function () {
      if (Date.now() < suppressClickUntil) return;
      toggle(tile);
    });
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
    checkBtn.disabled = picked.length === 0;
  }

  function lower(list) { return list.map(function (w) { return w.toLowerCase(); }).join(" "); }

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
      }).catch(function () {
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
    checkBtn.disabled = true;
    showBtn.disabled = true;
    if (!correct) {
      // show the right order in the answer line, wrong guess is replaced
      var used = {};
      picked = data.answer.map(function (word) {
        var tile = tiles.filter(function (t) { return !used[t.id] && t.text.toLowerCase() === word.toLowerCase(); })[0];
        used[tile.id] = true;
        return tile;
      });
    }
    render();
    Array.prototype.forEach.call(line.children, function (b) { b.classList.add(correct ? "ok" : "bad"); });
    Array.prototype.forEach.call(document.querySelectorAll(".tile"), function (b) { b.disabled = true; });
    showResult(correct);
  }

  checkBtn.addEventListener("click", function () {
    finish(lower(picked.map(function (t) { return t.text; })) === lower(data.answer));
  });
  showBtn.addEventListener("click", function () { finish(false); });

  render();
})();
