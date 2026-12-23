/* DKV eCharge card: shows one block (or all) of the DKV dashboard anywhere. */
const BLOCKS = {
  all: "Alles",
  totals: "Kosten und Erstattung (12 Monate)",
  overview: "Zuhause / nah / fern mit Prozent",
  home_monthly: "Erstattung zuhause pro Monat",
  public_monthly: "Öffentliche Kosten pro Monat",
  sessions: "Liste der öffentlichen Ladungen",
};
const RETRY_MS = 10000;

class DkvEchargeCard extends HTMLElement {
  static getStubConfig() {
    return { block: "all" };
  }

  static getConfigForm() {
    return {
      schema: [
        {
          name: "block",
          required: true,
          selector: {
            select: {
              mode: "list",
              options: Object.entries(BLOCKS).map(([value, label]) => ({ value, label })),
            },
          },
        },
      ],
      computeLabel: () => "Was soll die Karte zeigen?",
    };
  }

  setConfig(config) {
    const block = config.block || "all";
    if (!(block in BLOCKS)) {
      throw new Error(`Unbekannter Block "${block}". Möglich: ${Object.keys(BLOCKS).join(", ")}`);
    }
    this._block = block;
    this._applyLayout();
    this._load();
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    (this._cards || []).forEach((card) => (card.hass = hass));
    if (first) this._load();
  }

  /* Home Assistant tells the card when it fills a whole "panel" view. */
  set layout(layout) {
    this._layout = layout;
    this._applyLayout();
  }

  connectedCallback() {
    if (this._failed) this._load();
  }

  disconnectedCallback() {
    clearTimeout(this._timer);
  }

  getCardSize() {
    return this._block === "all" ? 12 : 4;
  }

  getGridOptions() {
    return { columns: this._block === "all" ? "full" : 12, rows: "auto" };
  }

  async _load() {
    if (!this._hass || !this._block) return;
    clearTimeout(this._timer);
    const run = (this._run = (this._run || 0) + 1);
    try {
      const [helpers, data] = await Promise.all([
        window.loadCardHelpers(),
        this._hass.callWS({ type: "dkv_echarge/blocks" }),
      ]);
      if (run !== this._run) return;
      this._failed = false;
      this._render(helpers, data);
    } catch (err) {
      if (run !== this._run) return;
      this._failed = true;
      this._message(err.message || String(err));
      if (this.isConnected) this._timer = setTimeout(() => this._load(), RETRY_MS);
    }
  }

  _render(helpers, { blocks, columns }) {
    const shown = this._block === "all" ? columns : [[this._block]];
    this._cards = shown.map((names) => {
      const cards = names.flatMap((name) =>
        name === "totals"
          ? [{ type: "grid", columns: 2, square: false, cards: blocks[name] }]
          : blocks[name]
      );
      const card = helpers.createCardElement({ type: "vertical-stack", cards });
      card.hass = this._hass;
      return card;
    });
    const grid = document.createElement("div");
    grid.style.cssText =
      "display:grid;gap:16px;align-items:start;" +
      "grid-template-columns:repeat(auto-fit,minmax(min(100%,340px),1fr))";
    grid.append(...this._cards);
    this.replaceChildren(grid);
  }

  _applyLayout() {
    // Panel views have no padding of their own.
    this.style.display = "block";
    this.style.padding = this._layout === "panel" ? "16px" : "";
  }

  _message(text) {
    this._cards = [];
    const card = document.createElement("ha-card");
    card.style.padding = "16px";
    card.textContent = `DKV eCharge: ${text}`;
    this.replaceChildren(card);
  }
}

window.customCards = window.customCards || [];
window.customCards.push({
  type: "dkv-echarge-card",
  name: "DKV eCharge",
  description: "Ladekosten, Erstattung und Ladungen von DKV, einzeln oder alles zusammen.",
  preview: true,
});

/*
 * This file can load before the Home Assistant app. The app then swaps in its
 * own element registry, which does not know elements defined earlier, and the
 * card would show "Custom element doesn't exist". So wait for the app first.
 */
customElements.whenDefined("home-assistant").then(() => {
  if (!window.customElements.get("dkv-echarge-card")) {
    window.customElements.define("dkv-echarge-card", DkvEchargeCard);
  }
});
