// Text-to-speech with the voices built into the phone (Web Speech API): free, no server involved.
// window.speak(text) is also used by practice.js. Buttons: <button class="speak" data-text="...">.
(function () {
  if (!("speechSynthesis" in window) || !("SpeechSynthesisUtterance" in window)) {
    document.documentElement.classList.add("no-speech");   // CSS hides the buttons
    return;
  }

  function pickVoice() {
    var voices = window.speechSynthesis.getVoices() || [];   // may be empty until the phone has loaded them
    return voices.filter(function (v) { return v.lang === "en-US" || v.lang === "en_US"; })[0] || null;
  }

  window.speak = function (text) {
    if (!text) return;
    var synth = window.speechSynthesis;
    if (synth.speaking || synth.pending) synth.cancel();
    var u = new SpeechSynthesisUtterance(text);
    u.lang = "en-US";                  // American English (use "en-GB" for British)
    u.rate = 0.9;                      // a little slower than normal, easier to follow
    var voice = pickVoice();
    if (voice) u.voice = voice;
    synth.speak(u);                    // iOS only allows this inside a tap handler
  };

  // One listener for all speaker buttons, including those that htmx adds to the page later.
  document.addEventListener("click", function (e) {
    var btn = e.target.closest ? e.target.closest(".speak") : null;
    if (!btn) return;
    e.preventDefault();
    window.speak(btn.getAttribute("data-text"));
  });
})();
