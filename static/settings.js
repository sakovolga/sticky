// Settings page: list the English voices of this device, tap one to choose it and hear it.
(function () {
  var box = document.getElementById("voices");
  var msg = document.getElementById("voices-msg");
  var V = window.stickyVoice;
  var SAMPLE = "Words that stick.";

  if (!V) {   // speak.js found no speech support in this browser
    msg.textContent = "This browser cannot speak text aloud.";
    return;
  }

  function row(label, sub, selected, onTap) {
    var b = document.createElement("button");
    b.type = "button";
    b.className = "voice-row" + (selected ? " on" : "");
    if (selected) b.setAttribute("aria-pressed", "true");
    var name = document.createElement("b");
    name.textContent = label;
    b.appendChild(name);
    if (sub) {
      var small = document.createElement("small");
      small.textContent = sub;
      b.appendChild(small);
    }
    b.addEventListener("click", onTap);   // speech must start inside the tap, or iOS blocks it
    return b;
  }

  function render() {
    var voices = V.list();
    var saved = V.saved();
    var chosen = voices.filter(function (v) { return v.voiceURI === saved; })[0] || null;
    box.innerHTML = "";
    if (!voices.length) return false;
    msg.textContent = "";

    box.appendChild(row("Automatic", "American English", !chosen, function () {
      V.save("");
      window.speak(SAMPLE);
      render();
    }));
    voices.forEach(function (v) {
      box.appendChild(row(v.name, v.lang.replace("_", "-"), chosen === v, function () {
        V.save(v.voiceURI);
        window.speak(SAMPLE, v);
        render();
      }));
    });
    return true;
  }

  // iOS loads the voices a moment after the page opens: try again for a few seconds.
  var tries = 0;
  function waitForVoices() {
    if (render()) return;
    msg.textContent = tries < 10 ? "Loading voices..." : "No English voices found on this device.";
    if (++tries <= 10) setTimeout(waitForVoices, 300);
  }
  if ("onvoiceschanged" in window.speechSynthesis) window.speechSynthesis.addEventListener("voiceschanged", render);
  waitForVoices();
})();
