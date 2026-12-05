// PIN keypad (Alpine component): big touch buttons, usable without reading.
document.addEventListener('alpine:init', () => {
  Alpine.data('pinPad', (opts = {}) => ({
    min: opts.min || 4,
    max: opts.max || 6,
    confirm: !!opts.confirm,     // sign-up: type twice
    phase: 1,
    pin: '',
    pin1: '',
    get current() { return this.phase === 1 ? this.pin : this.pin1 },
    set current(v) { if (this.phase === 1) this.pin = v; else this.pin1 = v },
    get ready() { return this.current.length >= this.min },
    press(d) { if (this.current.length < this.max) this.current += String(d) },
    back() { this.current = this.current.slice(0, -1) },
    clear() { this.current = '' },
    next() {
      if (!this.ready) return;
      if (this.confirm && this.phase === 1) { this.phase = 2; return; }
      this.$refs.submit && this.$refs.submit.click();
    },
    restart() { this.phase = 1; this.pin = ''; this.pin1 = '' },
    key(e) {
      if (e.target.tagName === 'INPUT' && e.target.type !== 'hidden' && !e.target.readOnly) return;
      if (/^[0-9]$/.test(e.key)) { this.press(e.key); e.preventDefault(); }
      else if (e.key === 'Backspace') { this.back(); e.preventDefault(); }
      else if (e.key === 'Enter') { this.next(); e.preventDefault(); }
    },
  }));
});

// Read text aloud in the browser (accessibility for those who don't read)
window.raskl = window.raskl || {};
window.raskl.say = function (text) {
  if (!('speechSynthesis' in window)) return;
  const u = new SpeechSynthesisUtterance(text);
  u.lang = 'fr-FR'; u.rate = 0.95;
  speechSynthesis.cancel(); speechSynthesis.speak(u);
};
