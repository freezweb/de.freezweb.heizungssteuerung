/* Live SVG schematic. All actuator commands remain in the existing HA popups. */
class HeizungHydraulikCard extends HTMLElement {
  static value(binding, states, connected = true) {
    const raw = connected ? states[binding.entity]?.state : undefined;
    const valid = raw !== undefined && !['unknown', 'unavailable', ''].includes(raw);
    if (binding.kind === 'state') return valid && ['on', 'off'].includes(raw) ? raw : 'unknown';
    let value = '--';
    if (valid) {
      if (binding.kind === 'text') value = raw;
      else if (binding.labels) value = binding.labels[raw] ?? '--';
      else if (Number.isFinite(Number(raw))) value = Number(raw).toFixed(binding.decimals ?? 1).replace('.', ',') + (binding.unit || '');
    }
    return (binding.prefix || '') + value;
  }

  setConfig(config) {
    if (!config.svg || !Array.isArray(config.bindings)) throw new Error('SVG and bindings required');
    this.config = config;
    if (!this.shadowRoot) this.attachShadow({mode: 'open'});
    this.shadowRoot.innerHTML = `<style>
      :host {display:block;min-width:0} ha-card {overflow:hidden;background:#001c24}
      .viewport {overflow:auto;max-width:100%;position:relative} svg {display:block;width:100%;height:auto}
      [role=button] {cursor:pointer;outline:none} [role=button]:focus {filter:drop-shadow(0 0 4px #fff)}
      [data-component=pump][data-status=on] path {fill:#ffd14f}
      [data-component=pump][data-status=on] circle:nth-child(2) {stroke:#ffd14f}
      [data-component=pump][data-status=off] path {fill:#66828a}
      [data-component=pump][data-status=unknown] {opacity:.4}
      .toolbar {display:flex;justify-content:flex-end;gap:4px;padding:4px 8px}
      button {background:none;color:#ddf5fa;border:0;width:36px;height:32px;cursor:pointer}
      ha-icon {--mdc-icon-size:20px} .notice {color:#ffd14f;font:14px sans-serif;margin-right:auto}
    </style><ha-card><div class="toolbar"><span class="notice" hidden>Verbindung unterbrochen</span>
      <button title="Ansicht verkleinern" aria-label="Ansicht verkleinern"><ha-icon icon="mdi:magnify-minus-outline"></ha-icon></button>
      <button title="Ansicht einpassen" aria-label="Ansicht einpassen"><ha-icon icon="mdi:fit-to-screen-outline"></ha-icon></button>
      <button title="Ansicht vergroessern" aria-label="Ansicht vergroessern"><ha-icon icon="mdi:magnify-plus-outline"></ha-icon></button>
      </div><div class="viewport"></div></ha-card>`;
    const parsed = new DOMParser().parseFromString(config.svg, 'image/svg+xml');
    if (parsed.querySelector('parsererror') || parsed.documentElement.localName !== 'svg') throw new Error('Invalid SVG');
    // No active or remote content is needed by a hydraulic schematic.
    for (const node of parsed.querySelectorAll('*')) {
      if (['script', 'foreignObject', 'iframe', 'image', 'use', 'a'].includes(node.localName)) throw new Error('Unsupported SVG element');
      for (const attr of node.attributes) {
        if (/^on/i.test(attr.name) || /href$/i.test(attr.name) || /url\(\s*[^#]/i.test(attr.value)) throw new Error('Active SVG content');
      }
    }
    this.svg = document.importNode(parsed.documentElement, true);
    this.shadowRoot.querySelector('.viewport').append(this.svg);
    this.nodes = new Map();
    for (const binding of config.bindings) {
      const node = this.svg.getElementById(binding.id);
      if (!node) throw new Error(`Missing SVG binding: ${binding.id}`);
      this.nodes.set(binding.id, node);
    }
    for (const item of config.actions || []) {
      const node = this.svg.getElementById(item.id);
      if (!node) throw new Error(`Missing SVG action: ${item.id}`);
      node.setAttribute('role', 'button'); node.setAttribute('tabindex', '0');
      node.setAttribute('aria-label', item.title);
      const activate = (event) => {
        event.stopPropagation();
        if (item.action.action === 'fire-dom-event') this.dispatchEvent(new CustomEvent('ll-custom', {detail:item.action,bubbles:true,composed:true}));
        else if (item.action.action === 'more-info') this.dispatchEvent(new CustomEvent('hass-more-info', {detail:{entityId:item.entity},bubbles:true,composed:true}));
      };
      node.addEventListener('click', activate);
      node.addEventListener('keydown', event => {if (['Enter', ' '].includes(event.key)) {event.preventDefault(); activate(event);}});
    }
    this.zoom = 1;
    const buttons = this.shadowRoot.querySelectorAll('button');
    buttons[0].onclick = () => this.setZoom(this.zoom - .5);
    buttons[1].onclick = () => this.setZoom(1);
    buttons[2].onclick = () => this.setZoom(this.zoom + .5);
    this.renderValues();
  }
  setZoom(value) {
    this.zoom = Math.max(1, Math.min(5, value));
    this.svg.style.width = `${100 * this.zoom}%`;
    this.svg.style.maxWidth = 'none';
  }
  set hass(value) {this._hass = value; this.renderValues();}
  renderValues() {
    if (!this.svg || !this._hass) return;
    const connected = this._hass.connected !== false;
    this.shadowRoot.querySelector('.notice').hidden = connected;
    for (const binding of this.config.bindings) {
      const node = this.nodes.get(binding.id);
      const value = HeizungHydraulikCard.value(binding, this._hass.states, connected);
      if (binding.kind === 'state') node.setAttribute('data-status', value);
      else {
        if (node.textContent !== value) node.textContent = value;
        if (binding.maxWidth) {
          node.removeAttribute('textLength'); node.removeAttribute('lengthAdjust');
          if (node.getComputedTextLength() > binding.maxWidth) {
            node.setAttribute('textLength', binding.maxWidth); node.setAttribute('lengthAdjust', 'spacingAndGlyphs');
          }
        }
      }
      if (binding.showWhen) node.style.display = connected && this._hass.states[binding.entity]?.state === binding.showWhen ? '' : 'none';
    }
  }
  getCardSize() {return 12;}
}
if (!customElements.get('heizung-hydraulik-card')) customElements.define('heizung-hydraulik-card', HeizungHydraulikCard);
