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
// Arabizi digits are letters, not numbers: "3andek" must not be read "trois andek".
// Only a digit glued to a letter is replaced, so real amounts like "12 DT" stay numbers.
const ARABIZI_SOUNDS = {'3': 'a', '7': 'h', '5': 'kh', '9': 'k', '2': '', '8': 'gh', '6': 't'};
window.raskl.spoken = function (text) {
  return String(text || '')
    .replace(/[✅]/g, '')
    .replace(/(\d)\s*DT\b/g, '$1 dinars')          // first, so "5DT" is not read "khDT"
    .replace(/\bDT\b/g, 'dinars')
    .replace(/(?<=[a-zA-ZÀ-ÿ])[235679]|[235679](?=[a-zA-ZÀ-ÿ])/g, d => ARABIZI_SOUNDS[d]);
};
window.raskl.say = function (text) {
  if (!('speechSynthesis' in window)) return;
  const u = new SpeechSynthesisUtterance(window.raskl.spoken(text));
  u.lang = 'fr-FR'; u.rate = 0.95;
  speechSynthesis.cancel(); speechSynthesis.speak(u);
};

// Money popup: shows the real calculation (balance − amount − fee) before asking the PIN.
document.addEventListener('alpine:init', () => {
  Alpine.data('moneyConfirm', (balance, feeKind = '', cap = 0) => ({
    open: false, balance, amount: 0,
    get feeAmt() { return feeKind === 'transfer' && this.amount > 0 ? Math.max(100, Math.min(1000, Math.round(this.amount * 0.01))) : 0; },
    get after() { return this.balance - this.amount - this.feeAmt; },
    fmt(m) { return (m / 1000).toFixed(3).replace('.', ',') + ' DT'; },
    openIt(el) {
      const form = el.closest('form');
      if (!form.reportValidity()) return;
      const raw = (form.querySelector('[name=amount]') || {}).value || '0';
      let a = Math.round(parseFloat(String(raw).replace(',', '.').replace(/\s/g, '')) * 1000) || 0;
      if (cap > 0) a = Math.min(a, cap);  // e.g. a jar never takes more than what is left to reach the goal
      if (a <= 0) { alert('Ekteb montant s7i7.'); return; }
      this.amount = a; this.open = true;
    },
  }));

  // Point: new declarations from collectors arrive live (bell badge + toast).
  Alpine.data('pointPing', (n0) => ({
    n: n0, toast: '',
    init() {
      setInterval(async () => {
        try {
          const r = await fetch('/p/inbox/ping', {headers: {'Accept': 'application/json'}});
          if (!r.ok) return;
          const j = await r.json();
          if (j.count > this.n && j.last) {
            this.toast = j.last;
            setTimeout(() => { this.toast = ''; }, 12000);
          }
          this.n = j.count;
        } catch (e) { /* offline: try again next tick */ }
      }, 5000);
    },
  }));

  // After a money operation: the balance visibly goes from "before" to "after".
  Alpine.data('moneyDone', (before, after) => ({
    show: true, shown: before,
    init() {
      const steps = 30; let i = 0;
      const t = setInterval(() => { i++; this.shown = Math.round(before + (after - before) * (i / steps)); if (i >= steps) clearInterval(t); }, 25);
    },
    fmt(m) { return (m / 1000).toFixed(3).replace('.', ',') + ' DT'; },
  }));
});
