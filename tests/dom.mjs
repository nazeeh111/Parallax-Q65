// Small DOM test double for the two offline reports.
export class Node {
  constructor(name) {
    this.tagName = name.toUpperCase();
    this.dataset = {};
    this.attrs = {};
    this.style = {};
    this.value = '';
    this.hidden = true;
    this.nodes = [];
    this.handlers = {};
    this.classList = {toggle: (k,v) => this[k] = v};
  }
  set textContent(v) { this.nodes = [String(v)]; }
  get textContent() { return this.nodes.map(x => x instanceof Node ? x.textContent : x).join(''); }
  setAttribute(k, v) { this.attrs[k] = v; }
  append(...items) { this.nodes.push(...items); }
  addEventListener(k, f) { this.handlers[k] = f; }
  click() { if (this.handlers.click) this.handlers.click(); }
  replaceChildren(...items) { this.nodes = items; }
  querySelector(name) { return this.nodes.find(x => x.tagName === name.toUpperCase()); }
}
