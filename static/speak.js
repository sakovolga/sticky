// Text-to-speech with the voices built into the phone (Web Speech API): free, no server involved.
// window.speak(text) is also used by practice.js. Buttons: <button class="speak" data-text="...">.
// window.stickyVoice is used by the Settings page (static/settings.js) to list and choose a voice.
(function () {
  if (!("speechSynthesis" in window) || !("SpeechSynthesisUtterance" in window)) {
    document.documentElement.classList.add("no-speech");   // CSS hides the buttons
    return;
  }
  var synth = window.speechSynthesis;
  var KEY = "sticky.voice";   // the chosen voice is stored on this device only (voices differ per device)

  function savedVoiceURI() {
    try { return window.localStorage.getItem(KEY); } catch (e) { return null; }
  }
  function saveVoiceURI(uri) {   // empty = automatic
    try {
      if (uri) window.localStorage.setItem(KEY, uri); else window.localStorage.removeItem(KEY);
    } catch (e) { /* storage blocked: the choice just will not be remembered */ }
  }

  // English voices of this device, sorted by language and name. The list may be empty
  // for a moment after the page opens (the phone loads voices later).
  function englishVoices() {
    var all = synth.getVoices() || [];
    return all.filter(function (v) { return /^en[-_]/i.test(v.lang); })
              .sort(function (a, b) { return (a.lang + a.name).localeCompare(b.lang + b.name); });
  }

  // The voice to use: the one chosen in Settings (if it still exists), otherwise any American English one.
  function pickVoice() {
    var english = englishVoices();
    var uri = savedVoiceURI();
    if (uri) {
      var chosen = english.filter(function (v) { return v.voiceURI === uri; })[0];
      if (chosen) return chosen;
    }
    return english.filter(function (v) { return /^en[-_]US$/i.test(v.lang); })[0] || null;
  }

  // speak(text) uses the chosen voice; speak(text, voice) is for previews in Settings.
  window.speak = function (text, voice) {
    if (!text) return;
    if (synth.speaking || synth.pending) synth.cancel();
    var u = new SpeechSynthesisUtterance(text);
    u.lang = "en-US";
    u.rate = 0.9;                      // a little slower than normal, easier to follow
    voice = voice || pickVoice();
    if (voice) { u.voice = voice; u.lang = voice.lang; }   // an en-GB voice reads British English
    synth.speak(u);                    // iOS only allows this inside a tap handler
  };

  window.stickyVoice = { list: englishVoices, saved: savedVoiceURI, save: saveVoiceURI };

  // One listener for all speaker buttons, including those that htmx adds to the page later.
  document.addEventListener("click", function (e) {
    var btn = e.target.closest ? e.target.closest(".speak") : null;
    if (!btn) return;
    e.preventDefault();
    window.speak(btn.getAttribute("data-text"));
  });
})();
