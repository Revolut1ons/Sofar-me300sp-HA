/* Sofar ME3000SP / ZCS Azzurro 3000SP — Built-in Home Assistant Lovelace Card v1.3.2 */

const CARD_VERSION = "1.3.2";

const MODES = [
  { id: "Auto", label: "Auto", icon: "mdi:autorenew", color: "#10b981" },
  { id: "Standby", label: "Standby", icon: "mdi:pause-circle-outline", color: "#64748b" },
  { id: "Carica Solo Esubero", label: "Solo Esubero", icon: "mdi:solar-power", color: "#f59e0b" },
  { id: "Carica Forzata", label: "Carica", icon: "mdi:battery-charging", color: "#3b82f6" },
  { id: "Scarica Forzata", label: "Scarica", icon: "mdi:battery-arrow-down", color: "#f97316" },
  { id: "Time of Use", label: "Time of Use", icon: "mdi:clock-outline", color: "#8b5cf6" },
  { id: "Solo Lettura", label: "Solo Lettura", icon: "mdi:eye-outline", color: "#475569" },
];

class SofarME3000SPCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = { title: "Sofar ME3000SP", prefix: "sofar_me3000sp" };
    this._detectedPrefix = null;
    this._hass = null;
    this._dragging = {};
    this._showDetails = false;
    this._showBattParams = false;
  }

  connectedCallback() {
    if (this._hass) {
      if (!this.shadowRoot.innerHTML) {
        this._render();
      } else {
        this._updateValues();
      }
    }
  }

  static getStubConfig() {
    return {
      title: "Sofar ME3000SP",
      prefix: "",
    };
  }

  static getConfigElement() {
    return document.createElement("sofar-me3000sp-card-editor");
  }

  setConfig(config) {
    const rawPrefix = (config.prefix || "").trim().replace(/^sensor\.|_$/g, "");
    this._config = {
      title: config.title || "Sofar ME3000SP",
      prefix: rawPrefix,
      show_details: Boolean(config.show_details),
      show_batt_params: Boolean(config.show_batt_params),
    };
    this._detectedPrefix = null;
    this._showDetails = this._config.show_details;
    this._showBattParams = this._config.show_batt_params;
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    if (!this.shadowRoot.innerHTML) {
      this._render();
    } else {
      this._updateValues();
    }
  }

  getCardSize() {
    return 8;
  }

  _resolvePrefix() {
    const configured = this._config.prefix || "sofar_me3000sp";
    if (!this._hass || !this._hass.states) return configured;

    const states = this._hass.states;
    // 1. If user explicitly set a prefix and it exists, use it directly
    if (
      this._config.prefix &&
      (states[`sensor.${configured}_batteria_soc`] ||
        states[`select.${configured}_modalita_operativa`] ||
        states[`sensor.${configured}_conferma_inverter_ack`])
    ) {
      this._detectedPrefix = configured;
      return configured;
    }

    // 2. If default prefix exists, use it
    if (
      states["sensor.sofar_me3000sp_batteria_soc"] ||
      states["select.sofar_me3000sp_modalita_operativa"]
    ) {
      this._detectedPrefix = "sofar_me3000sp";
      return "sofar_me3000sp";
    }

    // 3. Cached auto-detected prefix still valid?
    if (
      this._detectedPrefix &&
      (states[`sensor.${this._detectedPrefix}_batteria_soc`] ||
        states[`select.${this._detectedPrefix}_modalita_operativa`])
    ) {
      return this._detectedPrefix;
    }

    // 4. Auto-detect prefix from any matching entity in hass.states
    const patterns = [
      /^sensor\.(.+)_batteria_soc$/,
      /^select\.(.+)_modalita_operativa$/,
      /^sensor\.(.+)_conferma_inverter_ack$/,
      /^sensor\.(.+)_ct1_rete_potenza_netta$/,
      /^sensor\.(.+)_stato_attuale$/,
    ];
    const allIds = Object.keys(states);
    for (const rx of patterns) {
      for (const eid of allIds) {
        const m = eid.match(rx);
        if (m && m[1]) {
          this._detectedPrefix = m[1];
          return m[1];
        }
      }
    }

    // 5. Fallback via hass.entities registry (platform === 'sofar_me3000sp')
    if (this._hass.entities) {
      for (const [eid, meta] of Object.entries(this._hass.entities)) {
        if (meta && meta.platform === "sofar_me3000sp") {
          const m = eid.match(/^[a-z]+\.(.+)_(?:batteria_soc|modalita_operativa|stato_attuale|conferma_inverter_ack)$/);
          if (m && m[1]) {
            this._detectedPrefix = m[1];
            return m[1];
          }
        }
      }
    }

    return configured;
  }

  _eid(domain, suffix) {
    const pfx = this._resolvePrefix();
    const direct = `${domain}.${pfx}_${suffix}`;
    if (this._hass && this._hass.states && this._hass.states[direct]) {
      return direct;
    }
    // Fallback: match by suffix within same domain if entity registry renamed slightly
    if (this._hass && this._hass.states) {
      const end = `_${suffix}`;
      for (const eid of Object.keys(this._hass.states)) {
        if (eid.startsWith(`${domain}.`) && eid.endsWith(end)) {
          const meta = this._hass.entities && this._hass.entities[eid];
          if (!meta || meta.platform === "sofar_me3000sp" || eid.includes(pfx)) {
            return eid;
          }
        }
      }
    }
    return direct;
  }

  _firstExistingEid(domain, suffixes) {
    if (!this._hass) return this._eid(domain, suffixes[0]);
    for (const s of suffixes) {
      const id = this._eid(domain, s);
      if (this._hass.states[id]) return id;
    }
    return this._eid(domain, suffixes[0]);
  }

  _st(domain, suffix, fallback = "—") {
    if (!this._hass) return fallback;
    const obj = this._hass.states[this._eid(domain, suffix)];
    if (!obj || obj.state === "unknown" || obj.state === "unavailable") return fallback;
    return obj.state;
  }

  _num(domain, suffix, fallback = 0) {
    const v = parseFloat(this._st(domain, suffix, ""));
    return Number.isFinite(v) ? v : fallback;
  }

  _call(domain, service, data) {
    if (!this._hass) return;
    this._hass.callService(domain, service, data);
  }

  _render() {
    this.shadowRoot.innerHTML = `
      <style>
        :host {
          display: block;
          --sf-bg: var(--ha-card-background, var(--card-background-color, #1c1f26));
          --sf-surface: rgba(127, 140, 160, 0.10);
          --sf-border: rgba(127, 140, 160, 0.20);
          --sf-text: var(--primary-text-color, #f1f5f9);
          --sf-sub: var(--secondary-text-color, #94a3b8);
          --sf-accent: #38bdf8;
        }
        ha-card {
          padding: 16px;
          border-radius: var(--ha-card-border-radius, 16px);
          color: var(--sf-text);
          font-family: var(--paper-font-body1_-_font-family, Roboto, sans-serif);
          overflow: hidden;
        }
        .header {
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 10px;
          margin-bottom: 14px;
        }
        .title-wrap {
          display: flex;
          align-items: center;
          gap: 10px;
          min-width: 0;
        }
        .logo-badge {
          width: 38px;
          height: 38px;
          border-radius: 11px;
          background: linear-gradient(135deg, #0ea5e9, #10b981);
          display: flex;
          align-items: center;
          justify-content: center;
          color: #fff;
          flex-shrink: 0;
          box-shadow: 0 4px 12px rgba(14, 165, 233, 0.30);
        }
        .title-text {
          font-size: 16px;
          font-weight: 700;
          line-height: 1.2;
          white-space: nowrap;
          overflow: hidden;
          text-overflow: ellipsis;
        }
        .subtitle {
          font-size: 11.5px;
          color: var(--sf-sub);
          margin-top: 2px;
        }
        .status-pill {
          padding: 5px 11px;
          border-radius: 999px;
          font-size: 12px;
          font-weight: 700;
          white-space: nowrap;
          border: 1px solid transparent;
        }
        .pill-charge { background: rgba(16, 185, 129, 0.18); color: #10b981; border-color: rgba(16, 185, 129, 0.35); }
        .pill-discharge { background: rgba(249, 115, 22, 0.18); color: #f97316; border-color: rgba(249, 115, 22, 0.35); }
        .pill-idle { background: rgba(100, 116, 139, 0.18); color: #94a3b8; border-color: rgba(100, 116, 139, 0.30); }
        .pill-fault { background: rgba(239, 68, 68, 0.20); color: #ef4444; border-color: rgba(239, 68, 68, 0.40); }

        .battery-hero {
          background: var(--sf-surface);
          border: 1px solid var(--sf-border);
          border-radius: 14px;
          padding: 14px;
          margin-bottom: 14px;
        }
        .battery-top {
          display: flex;
          align-items: baseline;
          justify-content: space-between;
          margin-bottom: 8px;
        }
        .soc-big {
          font-size: 32px;
          font-weight: 800;
          letter-spacing: -0.5px;
          line-height: 1;
        }
        .soc-unit {
          font-size: 16px;
          font-weight: 600;
          color: var(--sf-sub);
          margin-left: 2px;
        }
        .batt-power {
          font-size: 20px;
          font-weight: 700;
        }
        .bar-track {
          height: 10px;
          width: 100%;
          border-radius: 999px;
          background: rgba(148, 163, 184, 0.22);
          overflow: hidden;
          margin-bottom: 12px;
        }
        .bar-fill {
          height: 100%;
          border-radius: 999px;
          transition: width 0.5s ease, background 0.4s ease;
          background: linear-gradient(90deg, #0ea5e9, #10b981);
        }
        .batt-metrics {
          display: grid;
          grid-template-columns: repeat(4, 1fr);
          gap: 6px;
          text-align: center;
        }
        .mini-stat {
          background: rgba(127, 140, 160, 0.08);
          border-radius: 9px;
          padding: 6px 4px;
        }
        .mini-label {
          font-size: 10.5px;
          color: var(--sf-sub);
          margin-bottom: 2px;
        }
        .mini-val {
          font-size: 13px;
          font-weight: 700;
        }

        .section-title {
          font-size: 11px;
          font-weight: 700;
          text-transform: uppercase;
          letter-spacing: 0.6px;
          color: var(--sf-sub);
          margin: 12px 0 8px 2px;
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 8px;
        }
        .ct-grid {
          display: grid;
          grid-template-columns: repeat(3, 1fr);
          gap: 8px;
          margin-bottom: 14px;
        }
        .ct-tile {
          background: var(--sf-surface);
          border: 1px solid var(--sf-border);
          border-radius: 12px;
          padding: 9px 8px;
          text-align: center;
        }
        .ct-tile ha-icon {
          --mdc-icon-size: 18px;
          margin-bottom: 2px;
        }
        .ct-val {
          font-size: 15px;
          font-weight: 800;
          margin-top: 2px;
        }
        .ct-sub {
          font-size: 10.5px;
          color: var(--sf-sub);
        }

        .modes-grid {
          display: grid;
          grid-template-columns: repeat(3, 1fr);
          gap: 7px;
          margin-bottom: 8px;
        }
        .mode-btn {
          appearance: none;
          border: 1px solid var(--sf-border);
          background: var(--sf-surface);
          color: var(--sf-text);
          border-radius: 11px;
          padding: 9px 6px;
          cursor: pointer;
          display: flex;
          flex-direction: column;
          align-items: center;
          gap: 4px;
          font-size: 11.5px;
          font-weight: 600;
          transition: transform 0.12s ease, background 0.2s ease, border-color 0.2s ease;
        }
        .mode-btn:active { transform: scale(0.96); }
        .mode-btn ha-icon { --mdc-icon-size: 20px; }
        .mode-btn.active {
          color: #fff;
          border-color: transparent;
          box-shadow: 0 3px 10px rgba(0, 0, 0, 0.22);
        }
        .mode-row-extra {
          display: flex;
          gap: 7px;
          margin-bottom: 12px;
        }
        .mode-btn.wide {
          flex: 1;
          flex-direction: row;
          justify-content: center;
          padding: 8px 10px;
        }

        .controls-box {
          background: var(--sf-surface);
          border: 1px solid var(--sf-border);
          border-radius: 13px;
          padding: 12px;
          margin-bottom: 10px;
        }
        .slider-row { margin-bottom: 10px; }
        .slider-row:last-child { margin-bottom: 0; }
        .slider-head {
          display: flex;
          justify-content: space-between;
          font-size: 12.5px;
          font-weight: 600;
          margin-bottom: 4px;
        }
        .slider-val { color: var(--sf-accent); font-weight: 700; }
        input[type="range"] {
          width: 100%;
          accent-color: #0ea5e9;
          cursor: pointer;
          margin: 2px 0;
        }
        .soc-sliders {
          display: grid;
          grid-template-columns: 1fr 1fr;
          gap: 12px;
          margin-top: 8px;
        }
        .tou-row {
          display: grid;
          grid-template-columns: 1fr 1fr;
          gap: 10px;
          margin-top: 10px;
          padding-top: 10px;
          border-top: 1px solid var(--sf-border);
        }
        .time-field {
          display: flex;
          flex-direction: column;
          gap: 4px;
          font-size: 11.5px;
          color: var(--sf-sub);
          font-weight: 600;
        }
        input[type="time"] {
          background: rgba(127, 140, 160, 0.14);
          border: 1px solid var(--sf-border);
          border-radius: 8px;
          color: var(--sf-text);
          padding: 6px 8px;
          font-size: 13px;
          font-weight: 700;
          font-family: inherit;
        }

        /* Explicit Read / Write Action Row */
        .rw-row {
          display: grid;
          grid-template-columns: 1fr 1fr;
          gap: 8px;
          margin-bottom: 10px;
        }
        .rw-btn {
          appearance: none;
          border: 1px solid var(--sf-border);
          border-radius: 11px;
          padding: 10px 10px;
          font-size: 12.5px;
          font-weight: 700;
          cursor: pointer;
          display: flex;
          align-items: center;
          justify-content: center;
          gap: 6px;
          color: #fff;
          transition: transform 0.12s ease, box-shadow 0.2s ease, background 0.2s ease;
        }
        .rw-btn:active { transform: scale(0.97); }
        .rw-btn ha-icon { --mdc-icon-size: 18px; }
        .btn-read {
          background: linear-gradient(135deg, #334155, #475569);
          border-color: rgba(148, 163, 184, 0.35);
        }
        .btn-write {
          background: linear-gradient(135deg, #0284c7, #0ea5e9);
          border-color: rgba(56, 189, 248, 0.45);
        }
        .btn-write.pending {
          background: linear-gradient(135deg, #d97706, #f59e0b);
          border-color: rgba(251, 191, 36, 0.7);
          box-shadow: 0 0 14px rgba(245, 158, 11, 0.45);
          animation: pulsePending 1.6s infinite;
        }
        @keyframes pulsePending {
          0%, 100% { box-shadow: 0 0 8px rgba(245, 158, 11, 0.35); }
          50% { box-shadow: 0 0 18px rgba(245, 158, 11, 0.75); }
        }

        .ack-bar {
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 8px;
          background: rgba(14, 165, 233, 0.10);
          border: 1px solid rgba(14, 165, 233, 0.25);
          border-radius: 10px;
          padding: 8px 10px;
          font-size: 11.5px;
          margin-bottom: 8px;
        }
        .ack-text {
          min-width: 0;
          overflow: hidden;
          text-overflow: ellipsis;
          white-space: nowrap;
        }
        .ack-ok { color: #10b981; font-weight: 700; }
        .ack-warn { color: #f59e0b; font-weight: 700; }
        .ack-err { color: #ef4444; font-weight: 700; }
        .sync-badge {
          font-size: 10.5px;
          font-weight: 700;
          padding: 2px 8px;
          border-radius: 999px;
          flex-shrink: 0;
        }
        .sync-ok { background: rgba(16, 185, 129, 0.16); color: #10b981; }
        .sync-pending { background: rgba(245, 158, 11, 0.22); color: #f59e0b; }

        .toggle-btn {
          width: 100%;
          appearance: none;
          border: 1px solid var(--sf-border);
          background: var(--sf-surface);
          color: var(--sf-text);
          border-radius: 10px;
          font-size: 12px;
          font-weight: 600;
          cursor: pointer;
          padding: 8px 10px;
          margin-top: 6px;
          display: flex;
          align-items: center;
          justify-content: space-between;
        }
        .toggle-btn ha-icon { --mdc-icon-size: 18px; color: var(--sf-sub); }
        .details-panel {
          margin-top: 8px;
          padding: 10px;
          background: rgba(127, 140, 160, 0.06);
          border: 1px solid var(--sf-border);
          border-radius: 10px;
          display: grid;
          grid-template-columns: 1fr 1fr;
          gap: 6px 12px;
          font-size: 12px;
        }
        .detail-item {
          display: flex;
          justify-content: space-between;
          gap: 6px;
        }
        .detail-k { color: var(--sf-sub); }
        .detail-v { font-weight: 700; text-align: right; }
        .ro-note {
          grid-column: 1 / -1;
          font-size: 11px;
          color: var(--sf-sub);
          padding-top: 6px;
          border-top: 1px dashed var(--sf-border);
        }
        .hidden { display: none !important; }
      </style>

      <ha-card>
        <div class="header">
          <div class="title-wrap">
            <div class="logo-badge"><ha-icon icon="mdi:battery-charging-high"></ha-icon></div>
            <div>
              <div class="title-text" id="cardTitle"></div>
              <div class="subtitle" id="hwSubtitle">Caricamento...</div>
            </div>
          </div>
          <div class="status-pill pill-idle" id="statusPill">—</div>
        </div>

        <div class="battery-hero">
          <div class="battery-top">
            <div><span class="soc-big" id="socVal">--</span><span class="soc-unit">%</span></div>
            <div class="batt-power" id="battPowerVal">-- W</div>
          </div>
          <div class="bar-track"><div class="bar-fill" id="socBar" style="width:0%"></div></div>
          <div class="batt-metrics">
            <div class="mini-stat"><div class="mini-label">Voltaggio</div><div class="mini-val" id="battVolt">-- V</div></div>
            <div class="mini-stat"><div class="mini-label">Corrente</div><div class="mini-val" id="battCurr">-- A</div></div>
            <div class="mini-stat"><div class="mini-label">Temp. Batt</div><div class="mini-val" id="battTemp">-- °C</div></div>
            <div class="mini-stat"><div class="mini-label">Cicli</div><div class="mini-val" id="battCycles">--</div></div>
          </div>
        </div>

        <div class="section-title">
          <span>Pinze CT &amp; Flussi Rete</span>
          <span id="gridAcInfo">-- V • -- Hz</span>
        </div>
        <div class="ct-grid">
          <div class="ct-tile">
            <ha-icon icon="mdi:transmission-tower" id="ct1Icon"></ha-icon>
            <div class="ct-sub">CT1 Rete</div>
            <div class="ct-val" id="ct1Val">-- W</div>
          </div>
          <div class="ct-tile">
            <ha-icon icon="mdi:solar-power" style="color:#f59e0b"></ha-icon>
            <div class="ct-sub">CT2 FV</div>
            <div class="ct-val" id="ct2Val">-- W</div>
          </div>
          <div class="ct-tile">
            <ha-icon icon="mdi:home-lightning-bolt" style="color:#38bdf8"></ha-icon>
            <div class="ct-sub">Carichi Casa</div>
            <div class="ct-val" id="loadVal">-- W</div>
          </div>
        </div>

        <div class="section-title">
          <span>Modalità Operativa</span>
          <span id="actionHint"></span>
        </div>
        <div class="modes-grid" id="modesMain"></div>
        <div class="mode-row-extra" id="modesExtra"></div>

        <div class="controls-box">
          <div class="slider-row">
            <div class="slider-head">
              <span>Potenza Target Carica / Scarica</span>
              <span class="slider-val" id="pwrSliderLabel">-- W</span>
            </div>
            <input type="range" id="pwrSlider" min="100" max="3000" step="100" value="1000" />
          </div>

          <div class="soc-sliders">
            <div class="slider-row">
              <div class="slider-head">
                <span>Max Carica</span>
                <span class="slider-val" id="maxSocLabel">--%</span>
              </div>
              <input type="range" id="maxSocSlider" min="20" max="100" step="5" value="100" />
            </div>
            <div class="slider-row">
              <div class="slider-head">
                <span>Min Scarica</span>
                <span class="slider-val" id="minSocLabel">--%</span>
              </div>
              <input type="range" id="minSocSlider" min="10" max="90" step="5" value="20" />
            </div>
          </div>

          <div class="tou-row">
            <label class="time-field">
              <span>TOU Inizio Carica</span>
              <input type="time" id="touStart" />
            </label>
            <label class="time-field">
              <span>TOU Fine Carica</span>
              <input type="time" id="touEnd" />
            </label>
          </div>
        </div>

        <div class="rw-row">
          <button class="rw-btn btn-read" id="readBtn">
            <ha-icon icon="mdi:download-network-outline"></ha-icon>
            <span>Leggi da Inverter</span>
          </button>
          <button class="rw-btn btn-write" id="writeBtn">
            <ha-icon icon="mdi:upload-network-outline"></ha-icon>
            <span id="writeBtnLabel">Scrivi su Inverter</span>
          </button>
        </div>

        <div class="ack-bar">
          <div class="ack-text" id="ackText">Pronto...</div>
          <span class="sync-badge sync-ok" id="syncBadge">Sincronizzato</span>
        </div>

        <!-- Hardware Battery Parameters (0x10B0-0x10BC) -->
        <button class="toggle-btn" id="battParamsToggle">
          <span>🔋 Parametri Batteria Hardware (0x10B0)</span>
          <ha-icon id="battParamsChevron" icon="mdi:chevron-down"></ha-icon>
        </button>
        <div class="details-panel hidden" id="battParamsPanel">
          <div class="detail-item"><span class="detail-k">Tipo Batteria</span><span class="detail-v" id="bpType">--</span></div>
          <div class="detail-item"><span class="detail-k">Capacità</span><span class="detail-v" id="bpCap">--</span></div>
          <div class="detail-item"><span class="detail-k">V Max Carica</span><span class="detail-v" id="bpMaxV">--</span></div>
          <div class="detail-item"><span class="detail-k">A Max Carica</span><span class="detail-v" id="bpMaxA">--</span></div>
          <div class="detail-item"><span class="detail-k">Sovratensione</span><span class="detail-v" id="bpOvV">--</span></div>
          <div class="detail-item"><span class="detail-k">V Min Scarica</span><span class="detail-v" id="bpMinV">--</span></div>
          <div class="detail-item"><span class="detail-k">A Max Scarica</span><span class="detail-v" id="bpMaxDA">--</span></div>
          <div class="detail-item"><span class="detail-k">Sottotensione</span><span class="detail-v" id="bpUvV">--</span></div>
          <div class="detail-item"><span class="detail-k">DOD On-Grid</span><span class="detail-v" id="bpDod">--</span></div>
          <div class="detail-item"><span class="detail-k">DOD EPS</span><span class="detail-v" id="bpEpsDod">--</span></div>
          <div class="detail-item"><span class="detail-k">V Empty</span><span class="detail-v" id="bpEmptyV">--</span></div>
          <div class="detail-item"><span class="detail-k">V Full</span><span class="detail-v" id="bpFullV">--</span></div>
          <div class="ro-note">ℹ️ Premi <b>Leggi da Inverter</b> per aggiornare questi 12 parametri in tempo reale. Sul firmware V290 i registri 0x10B0–0x10BC sono in sola lettura via Modbus (modificabili dal display dell'inverter).</div>
        </div>

        <!-- Daily Energy & Diagnostics -->
        <button class="toggle-btn" id="detailsToggle">
          <span>⚡ Energie Oggi &amp; Diagnostica Inverter</span>
          <ha-icon id="detailsChevron" icon="mdi:chevron-down"></ha-icon>
        </button>
        <div class="details-panel hidden" id="detailsPanel">
          <div class="detail-item"><span class="detail-k">Prelevata oggi</span><span class="detail-v" id="dImport">--</span></div>
          <div class="detail-item"><span class="detail-k">Immessa oggi</span><span class="detail-v" id="dExport">--</span></div>
          <div class="detail-item"><span class="detail-k">Carichi oggi</span><span class="detail-v" id="dLoad">--</span></div>
          <div class="detail-item"><span class="detail-k">FV oggi</span><span class="detail-v" id="dPv">--</span></div>
          <div class="detail-item"><span class="detail-k">Carica batt. oggi</span><span class="detail-v" id="dBChg">--</span></div>
          <div class="detail-item"><span class="detail-k">Scarica batt. oggi</span><span class="detail-v" id="dBDis">--</span></div>
          <div class="detail-item"><span class="detail-k">Temp. Inverter</span><span class="detail-v" id="dTempIn">--</span></div>
          <div class="detail-item"><span class="detail-k">Temp. Dissipatore</span><span class="detail-v" id="dTempHs">--</span></div>
          <div class="detail-item"><span class="detail-k">TOU Hardware</span><span class="detail-v" id="dHwTou">--</span></div>
          <div class="detail-item"><span class="detail-k">Allarmi</span><span class="detail-v" id="dFault">--</span></div>
        </div>
      </ha-card>
    `;

    // Render mode buttons (selects draft mode; user presses Scrivi su Inverter to commit)
    const mainWrap = this.shadowRoot.getElementById("modesMain");
    const extraWrap = this.shadowRoot.getElementById("modesExtra");
    MODES.forEach((m, idx) => {
      const btn = document.createElement("button");
      btn.className = idx < 6 ? "mode-btn" : "mode-btn wide";
      btn.dataset.mode = m.id;
      btn.dataset.color = m.color;
      btn.innerHTML = `<ha-icon icon="${m.icon}"></ha-icon><span>${m.label}</span>`;
      btn.addEventListener("click", () => {
        this._call("select", "select_option", {
          entity_id: this._eid("select", "modalita_operativa"),
          option: m.id,
        });
      });
      (idx < 6 ? mainWrap : extraWrap).appendChild(btn);
    });

    this._wireSlider("pwrSlider", "pwrSliderLabel", "W", "potenza_target_carica_scarica");
    this._wireSlider("maxSocSlider", "maxSocLabel", "%", "limite_massimo_soc_carica");
    this._wireSlider("minSocSlider", "minSocLabel", "%", "limite_minimo_soc_scarica");
    this._wireTime("touStart", "tou_inizio_carica");
    this._wireTime("touEnd", "tou_fine_carica");

    // Read & Write explicit buttons
    this.shadowRoot.getElementById("readBtn").addEventListener("click", () => {
      this._call("button", "press", {
        entity_id: this._eid("button", "leggi_da_inverter"),
      });
    });
    this.shadowRoot.getElementById("writeBtn").addEventListener("click", () => {
      const writeEid = this._firstExistingEid("button", [
        "scrivi_su_inverter",
        "invia_comando_ora",
      ]);
      this._call("button", "press", { entity_id: writeEid });
    });

    this.shadowRoot.getElementById("battParamsToggle").addEventListener("click", () => {
      this._showBattParams = !this._showBattParams;
      this._applyPanelsVisibility();
    });
    this.shadowRoot.getElementById("detailsToggle").addEventListener("click", () => {
      this._showDetails = !this._showDetails;
      this._applyPanelsVisibility();
    });
    this._applyPanelsVisibility();
    this._updateValues();
  }

  _wireSlider(inputId, labelId, unit, suffix) {
    const el = this.shadowRoot.getElementById(inputId);
    const lbl = this.shadowRoot.getElementById(labelId);
    el.addEventListener("input", () => {
      this._dragging[inputId] = true;
      lbl.textContent = `${el.value} ${unit}`.trim();
    });
    el.addEventListener("change", () => {
      this._dragging[inputId] = false;
      this._call("number", "set_value", {
        entity_id: this._eid("number", suffix),
        value: Number(el.value),
      });
    });
  }

  _wireTime(inputId, suffix) {
    const el = this.shadowRoot.getElementById(inputId);
    el.addEventListener("change", () => {
      if (!el.value) return;
      const t = el.value.length === 5 ? `${el.value}:00` : el.value;
      this._call("time", "set_value", {
        entity_id: this._eid("time", suffix),
        time: t,
      });
    });
  }

  _applyPanelsVisibility() {
    const bp = this.shadowRoot.getElementById("battParamsPanel");
    const bpChev = this.shadowRoot.getElementById("battParamsChevron");
    if (bp) {
      bp.classList.toggle("hidden", !this._showBattParams);
      bpChev.setAttribute("icon", this._showBattParams ? "mdi:chevron-up" : "mdi:chevron-down");
    }
    const dp = this.shadowRoot.getElementById("detailsPanel");
    const dpChev = this.shadowRoot.getElementById("detailsChevron");
    if (dp) {
      dp.classList.toggle("hidden", !this._showDetails);
      dpChev.setAttribute("icon", this._showDetails ? "mdi:chevron-up" : "mdi:chevron-down");
    }
  }

  _updateValues() {
    if (!this._hass || !this.shadowRoot.getElementById("cardTitle")) return;
    const $ = (id) => this.shadowRoot.getElementById(id);

    $("cardTitle").textContent = this._config.title;
    const activePfx = this._resolvePrefix();
    const hasMainSensor = Boolean(
      this._hass.states[this._eid("sensor", "batteria_soc")] ||
      this._hass.states[this._eid("select", "modalita_operativa")]
    );
    const hwMode = this._st("sensor", "modalita_hardware_inverter", "—");
    const runMode = this._st("sensor", "stato_hardware_inverter", "—");
    $("hwSubtitle").textContent = hasMainSensor
      ? `HW: ${hwMode} • ${runMode}`
      : `⚠️ Entità non trovate (prefisso: ${activePfx})`;

    const soc = this._num("sensor", "batteria_soc", 0);
    const battW = this._num("sensor", "batteria_potenza", 0);
    const activity = this._st("sensor", "stato_attuale", "In Attesa");

    $("socVal").textContent = this._st("sensor", "batteria_soc", "--");
    const bar = $("socBar");
    bar.style.width = `${Math.max(0, Math.min(100, soc))}%`;
    if (soc <= 20) {
      bar.style.background = "linear-gradient(90deg, #ef4444, #f97316)";
    } else if (battW > 20) {
      bar.style.background = "linear-gradient(90deg, #0ea5e9, #10b981)";
    } else if (battW < -20) {
      bar.style.background = "linear-gradient(90deg, #f59e0b, #f97316)";
    } else {
      bar.style.background = "linear-gradient(90deg, #38bdf8, #22c55e)";
    }

    const pEl = $("battPowerVal");
    pEl.textContent = `${battW > 0 ? "+" : ""}${Math.round(battW)} W`;
    pEl.style.color = battW > 20 ? "#10b981" : battW < -20 ? "#f97316" : "var(--sf-sub)";

    const pill = $("statusPill");
    pill.textContent = activity;
    pill.className = "status-pill " + (
      activity.includes("Guasto")
        ? "pill-fault"
        : battW > 20
        ? "pill-charge"
        : battW < -20
        ? "pill-discharge"
        : "pill-idle"
    );

    $("battVolt").textContent = `${this._st("sensor", "batteria_voltaggio", "--")} V`;
    $("battCurr").textContent = `${this._st("sensor", "batteria_corrente", "--")} A`;
    $("battTemp").textContent = `${this._st("sensor", "batteria_temperatura", "--")} °C`;
    $("battCycles").textContent = this._st("sensor", "batteria_cicli", "--");

    const ct1 = this._num("sensor", "ct1_rete_potenza_netta", 0);
    const ct1El = $("ct1Val");
    ct1El.textContent = `${ct1 > 0 ? "+" : ""}${Math.round(ct1)} W`;
    ct1El.style.color = ct1 > 20 ? "#10b981" : ct1 < -20 ? "#ef4444" : "var(--sf-text)";
    $("ct1Icon").style.color = ct1 > 20 ? "#10b981" : ct1 < -20 ? "#ef4444" : "#94a3b8";

    $("ct2Val").textContent = `${Math.round(this._num("sensor", "ct2_fotovoltaico_potenza", 0))} W`;
    $("loadVal").textContent = `${Math.round(this._num("sensor", "carichi_casa_potenza", 0))} W`;
    $("gridAcInfo").textContent = `${this._st("sensor", "tensione_rete", "--")} V • ${this._st("sensor", "frequenza_rete", "--")} Hz`;

    const currentMode = this._st("select", "modalita_operativa", "");
    $("actionHint").textContent = this._st("sensor", "azione_attiva", "");
    this.shadowRoot.querySelectorAll(".mode-btn").forEach((btn) => {
      const isActive = btn.dataset.mode === currentMode;
      btn.classList.toggle("active", isActive);
      btn.style.background = isActive ? btn.dataset.color : "";
    });

    if (!this._dragging.pwrSlider) {
      const pwr = this._num("number", "potenza_target_carica_scarica", 1000);
      $("pwrSlider").value = pwr;
      $("pwrSliderLabel").textContent = `${Math.round(pwr)} W`;
    }
    if (!this._dragging.maxSocSlider) {
      const mx = this._num("number", "limite_massimo_soc_carica", 100);
      $("maxSocSlider").value = mx;
      $("maxSocLabel").textContent = `${Math.round(mx)}%`;
    }
    if (!this._dragging.minSocSlider) {
      const mn = this._num("number", "limite_minimo_soc_scarica", 20);
      $("minSocSlider").value = mn;
      $("minSocLabel").textContent = `${Math.round(mn)}%`;
    }

    const tStart = this._st("time", "tou_inizio_carica", "");
    const tEnd = this._st("time", "tou_fine_carica", "");
    if (tStart && $("touStart") !== this.shadowRoot.activeElement) {
      $("touStart").value = tStart.slice(0, 5);
    }
    if (tEnd && $("touEnd") !== this.shadowRoot.activeElement) {
      $("touEnd").value = tEnd.slice(0, 5);
    }

    // Pending changes indicator on Write button + ACK bar
    const pendingState = this._st("sensor", "stato_modifiche", "Sincronizzato");
    const isPending = pendingState === "Da scrivere";
    const writeBtn = $("writeBtn");
    writeBtn.classList.toggle("pending", isPending);
    $("writeBtnLabel").textContent = isPending ? "Scrivi Modifiche!" : "Scrivi su Inverter";

    const syncBadge = $("syncBadge");
    syncBadge.textContent = pendingState;
    syncBadge.className = "sync-badge " + (isPending ? "sync-pending" : "sync-ok");

    const ack = this._st("sensor", "conferma_inverter_ack", "Pronto...");
    const ackEl = $("ackText");
    ackEl.textContent = ack;
    ackEl.className = "ack-text " + (
      ack.startsWith("OK") || ack.startsWith("Lettura OK")
        ? "ack-ok"
        : ack.startsWith("Modifiche")
        ? "ack-warn"
        : ack.startsWith("ERR") || ack.startsWith("Eccezione")
        ? "ack-err"
        : ""
    );

    // Hardware Battery Params (0x10B0-0x10BC)
    $("bpType").textContent = this._st("sensor", "batteria_tipo_configurato", "--");
    $("bpCap").textContent = `${this._st("sensor", "batteria_capacita_configurata", "--")} Ah`;
    $("bpMaxV").textContent = `${this._st("sensor", "batteria_tensione_max_carica", "--")} V`;
    $("bpMaxA").textContent = `${this._st("sensor", "batteria_corrente_max_carica", "--")} A`;
    $("bpOvV").textContent = `${this._st("sensor", "batteria_protezione_sovratensione", "--")} V`;
    $("bpMinV").textContent = `${this._st("sensor", "batteria_tensione_min_scarica", "--")} V`;
    $("bpMaxDA").textContent = `${this._st("sensor", "batteria_corrente_max_scarica", "--")} A`;
    $("bpUvV").textContent = `${this._st("sensor", "batteria_protezione_sottotensione", "--")} V`;
    $("bpDod").textContent = `${this._st("sensor", "batteria_dod_configurato", "--")}%`;
    $("bpEpsDod").textContent = `${this._st("sensor", "batteria_dod_eps_configurato", "--")}%`;
    $("bpEmptyV").textContent = `${this._st("sensor", "batteria_tensione_scarica_empty", "--")} V`;
    $("bpFullV").textContent = `${this._st("sensor", "batteria_tensione_piena_full", "--")} V`;

    // Daily Energy & Diagnostics
    $("dImport").textContent = `${this._st("sensor", "energia_prelevata_oggi", "--")} kWh`;
    $("dExport").textContent = `${this._st("sensor", "energia_immessa_oggi", "--")} kWh`;
    $("dLoad").textContent = `${this._st("sensor", "energia_carichi_oggi", "--")} kWh`;
    $("dPv").textContent = `${this._st("sensor", "energia_fv_oggi", "--")} kWh`;
    $("dBChg").textContent = `${this._st("sensor", "energia_carica_batteria_oggi", "--")} kWh`;
    $("dBDis").textContent = `${this._st("sensor", "energia_scarica_batteria_oggi", "--")} kWh`;
    $("dTempIn").textContent = `${this._st("sensor", "inverter_temperatura_interna", "--")} °C`;
    $("dTempHs").textContent = `${this._st("sensor", "inverter_temperatura_dissipatore", "--")} °C`;
    $("dHwTou").textContent = this._st("sensor", "fascia_time_of_use_hardware", "--");
    $("dFault").textContent = this._st("sensor", "stato_allarmi", "--");
  }
}

class SofarME3000SPCardEditor extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = {};
  }

  setConfig(config) {
    this._config = { ...config };
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
  }

  _emit() {
    this.dispatchEvent(
      new CustomEvent("config-changed", {
        detail: { config: this._config },
        bubbles: true,
        composed: true,
      })
    );
  }

  _render() {
    this.shadowRoot.innerHTML = `
      <style>
        .editor { display: flex; flex-direction: column; gap: 12px; padding: 8px 0; }
        label { display: flex; flex-direction: column; gap: 4px; font-size: 13px; font-weight: 600; }
        input[type="text"] {
          padding: 8px 10px;
          border-radius: 8px;
          border: 1px solid var(--divider-color, #444);
          background: var(--card-background-color, #1e293b);
          color: var(--primary-text-color, #fff);
          font-size: 14px;
        }
        .chk { flex-direction: row; align-items: center; gap: 8px; cursor: pointer; }
      </style>
      <div class="editor">
        <label>
          <span>Titolo scheda</span>
          <input type="text" id="title" value="${this._config.title || "Sofar ME3000SP"}" />
        </label>
        <label>
          <span>Prefisso entità (lascia vuoto per rilevamento automatico)</span>
          <input type="text" id="prefix" placeholder="auto" value="${this._config.prefix || ""}" />
        </label>
        <label class="chk">
          <input type="checkbox" id="show_batt_params" ${this._config.show_batt_params ? "checked" : ""} />
          <span>Mostra Parametri Batteria Hardware sempre espansi</span>
        </label>
        <label class="chk">
          <input type="checkbox" id="show_details" ${this._config.show_details ? "checked" : ""} />
          <span>Mostra Energie &amp; Diagnostica sempre espansi</span>
        </label>
      </div>
    `;

    this.shadowRoot.getElementById("title").addEventListener("input", (e) => {
      this._config = { ...this._config, title: e.target.value };
      this._emit();
    });
    this.shadowRoot.getElementById("prefix").addEventListener("input", (e) => {
      this._config = { ...this._config, prefix: e.target.value };
      this._emit();
    });
    this.shadowRoot.getElementById("show_batt_params").addEventListener("change", (e) => {
      this._config = { ...this._config, show_batt_params: e.target.checked };
      this._emit();
    });
    this.shadowRoot.getElementById("show_details").addEventListener("change", (e) => {
      this._config = { ...this._config, show_details: e.target.checked };
      this._emit();
    });
  }
}

if (!customElements.get("sofar-me3000sp-card")) {
  customElements.define("sofar-me3000sp-card", SofarME3000SPCard);
}
if (!customElements.get("sofar-me3000sp-card-editor")) {
  customElements.define("sofar-me3000sp-card-editor", SofarME3000SPCardEditor);
}

window.customCards = window.customCards || [];
if (!window.customCards.some((c) => c.type === "sofar-me3000sp-card")) {
  window.customCards.push({
    type: "sofar-me3000sp-card",
    name: "Sofar ME3000SP / ZCS 3000SP Control Card",
    description:
      "Scheda completa con Leggi/Scrivi per monitorare batteria, parametri hardware, pinze CT e controllare tutte le modalità del Sofar ME3000SP.",
    preview: true,
  });
}

console.info(
  `%c SOFAR-ME3000SP-CARD %c v${CARD_VERSION} `,
  "color: #fff; background: #0ea5e9; font-weight: 700; border-radius: 4px 0 0 4px;",
  "color: #0ea5e9; background: #0f172a; font-weight: 700; border-radius: 0 4px 4px 0;"
);
