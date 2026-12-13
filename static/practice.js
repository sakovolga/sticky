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

  function makeButton(tile) {
    var b = document.createElement("button");
    b.type = "button";
    b.className = "tile";
    b.textContent = tile.text;
    b.addEventListener("click", function () {
      if (locked) return;
      if (isPicked(tile)) picked.splice(picked.indexOf(tile), 1);
      else picked.push(tile);
      render();
    });
    return b;
  }

  function render() {
    bank.innerHTML = "";
    line.innerHTML = "";
    tiles.forEach(function (t) { if (!isPicked(t)) bank.appendChild(makeButton(t)); });
    picked.forEach(function (t) { line.appendChild(makeButton(t)); });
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
