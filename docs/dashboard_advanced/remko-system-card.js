/**
 * Lovelace card for a simplified, live REMKO hydraulic overview.
 * Entity references are configured in YAML. The card only displays states
 * and opens Home Assistant's more-info dialogs.
 */
class RemkoSystemCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
  }

  /** Configure the entity mapping and create the static diagram once. */
  setConfig(config) {
    if (!config.entities || typeof config.entities !== "object") {
      throw new Error("Please configure the entities mapping.");
    }
    this.config = config;
    this.shadowRoot.innerHTML = `
      <style>
        :host { --pipe-off: #8895a4; --warm: #e87934; --cold: #268bd2;
          --surface: var(--secondary-background-color, #eef2f6); display: block; }
        ha-card { padding: 18px; color: var(--primary-text-color); }
        header { display: flex; align-items: center; justify-content: space-between;
          gap: 12px; flex-wrap: wrap; margin-bottom: 12px; }
        h2 { font-size: 19px; font-weight: 600; margin: 0; }
        small { color: var(--secondary-text-color); }
        .status { padding: 6px 12px; border-radius: 20px; font-weight: 600;
          background: var(--surface); color: var(--secondary-text-color); }
        .status.heating, .status.dhw { color: #a64c16; background: #ffecd9; }
        .status.cooling, .status.defrost { color: #125c9a; background: #dcefff; }
        .status.fault { color: #a51923; background: #ffe3e5; }
        svg { display: block; width: 100%; height: auto; }
        .device { fill: var(--surface); stroke: var(--divider-color, #aeb8c2); stroke-width: 1.5; }
        .metal { fill: #bdc9d5; stroke: #718294; stroke-width: 1.5; }
        .label { font-size: 16px; font-weight: 600; fill: var(--primary-text-color, #243446); }
        .sub { font-size: 13px; fill: var(--secondary-text-color, #627285); }
        .value { font-size: 16px; font-weight: 600; fill: var(--primary-text-color, #243446); }
        .pipe, .flow { fill: none; stroke-linecap: round; stroke-linejoin: round; }
        .pipe { stroke: var(--pipe-off); stroke-width: 7; opacity: .8; }
        .pipe.warm { stroke: var(--warm); } .pipe.cold { stroke: var(--cold); }
        .flow { stroke: #fff; stroke-width: 2; stroke-dasharray: 4 15; opacity: 0; }
        .flow.running { opacity: .85; animation: flow 1.2s linear infinite; }
        .fan { transform-origin: 88px 143px; }
        .fan.running { animation: spin 2s linear infinite; }
        @keyframes spin { to { transform: rotate(360deg); } }
        @keyframes flow { to { stroke-dashoffset: -38; } }
        .clickable { cursor: pointer; }
        .clickable:focus-visible { outline: 2px solid var(--primary-color, #268bd2); }
        .metrics { display: grid; grid-template-columns: repeat(auto-fit, minmax(125px, 1fr));
          gap: 8px; margin-top: 12px; }
        button { border: 0; border-radius: 10px; text-align: left; cursor: pointer;
          color: inherit; background: var(--surface); padding: 10px 12px; font: inherit; }
        button:focus-visible { outline: 2px solid var(--primary-color); }
        button:disabled { cursor: default; }
        button span { display: block; color: var(--secondary-text-color); font-size: 12px; }
        button strong { display: block; margin-top: 4px; font-size: 16px; }
        @media (prefers-reduced-motion: reduce) { .flow.running, .fan.running { animation: none; } }
      </style>
      <ha-card>
        <header><div><h2>Live-Anlagenübersicht</h2><small>Wärmepumpe · vereinfachtes Hydraulikschema</small></div>
          <div class="status" id="status" role="status">Unbekannt</div>
        </header>
        <svg viewBox="0 0 640 340" aria-label="Hydraulikschema mit Innen- und Außengerät">
          <!-- Die Leitungen zeigen den jeweiligen Betriebszustand schematisch. -->
          <path d="M150 123 H205 M150 161 H205" fill="none" stroke="#8895a4" stroke-width="4" stroke-dasharray="6 5"/>
          <text x="177" y="106" text-anchor="middle" class="sub">Kältekreis</text>
          <path id="supply" class="pipe" d="M345 112 H420"/>
          <path id="return" class="pipe" d="M420 194 H345"/>
          <path id="hc-supply" class="pipe" d="M420 112 V75 H495"/>
          <path id="hc-return" class="pipe" d="M495 149 H446 V194 H420"/>
          <path id="dhw-supply" class="pipe" d="M420 112 V242 H495"/>
          <path id="dhw-return" class="pipe" d="M495 296 H392 V194 H420"/>
          <path id="supply-flow" class="flow" d="M345 112 H420"/>
          <path id="return-flow" class="flow" d="M420 194 H345"/>
          <path id="hc-supply-flow" class="flow" d="M420 112 V75 H495"/>
          <path id="hc-return-flow" class="flow" d="M495 149 H446 V194 H420"/>
          <path id="dhw-supply-flow" class="flow" d="M420 112 V242 H495"/>
          <path id="dhw-return-flow" class="flow" d="M495 296 H392 V194 H420"/>
          <g data-key="fan" class="clickable" tabindex="0" role="button" aria-label="Außenlüfter Details">
            <rect x="22" y="62" width="128" height="218" rx="8" class="device"/>
            <rect x="32" y="73" width="108" height="130" rx="5" class="metal"/>
            <circle cx="88" cy="143" r="44" fill="#334455" stroke="#64788c" stroke-width="4"/>
            <g id="fan" class="fan" fill="#aebdcb">
              <path id="blade" d="M88 143 Q66 123 82 106 Q99 106 88 143"/>
              <use href="#blade" transform="rotate(72 88 143)"/>
              <use href="#blade" transform="rotate(144 88 143)"/>
              <use href="#blade" transform="rotate(216 88 143)"/>
              <use href="#blade" transform="rotate(288 88 143)"/>
              <circle cx="88" cy="143" r="8" fill="#d9e3eb"/>
            </g>
            <text x="86" y="226" text-anchor="middle" class="value" id="fan-value">–</text>
          </g>
          <g data-key="frequency" class="clickable" tabindex="0" role="button" aria-label="Verdichter Details">
            <rect x="35" y="234" width="102" height="38" rx="5" fill="var(--ha-card-background, var(--card-background-color, #fff))"/>
            <text x="86" y="249" text-anchor="middle" class="sub">Verdichter</text>
            <text x="86" y="266" text-anchor="middle" class="value" id="frequency-value">–</text>
          </g>
          <text x="86" y="43" text-anchor="middle" class="label">Außengerät</text>
          <g data-key="pump" class="clickable" tabindex="0" role="button" aria-label="Hydraulikpumpe Details">
            <rect x="205" y="56" width="140" height="190" rx="9" class="device"/>
            <rect x="220" y="70" width="110" height="45" rx="5" fill="#34495b"/>
            <rect x="228" y="78" width="55" height="26" rx="2" fill="#d2e8e4"/>
            <circle cx="313" cy="92" r="6" fill="#8fc8ad"/>
            <text x="275" y="140" text-anchor="middle" class="sub">Pumpendrehzahl</text>
            <text x="275" y="164" text-anchor="middle" class="value" id="pump-diagram-value">–</text>
            <path d="M224 178 H326" stroke="var(--divider-color, #aeb8c2)"/>
            <text x="275" y="201" text-anchor="middle" class="sub">Innengerät</text>
            <text x="275" y="224" text-anchor="middle" class="label">REMKO</text>
          </g>
          <text x="275" y="36" text-anchor="middle" class="label">Hydraulikmodul</text>
          <g data-key="pump" class="clickable" tabindex="0" role="button" aria-label="Pumpendrehzahl Details">
            <circle cx="380" cy="112" r="15" class="device"/>
            <path d="m374 104 13 8 -13 8z" fill="#72869a"/>
            <text x="380" y="89" text-anchor="middle" class="sub">Pumpe</text>
          </g>
          <g data-key="flowTemp" class="clickable" tabindex="0" role="button" aria-label="Vorlauftemperatur Details">
            <text x="456" y="60" text-anchor="middle" class="value" id="flowTemp-value">–</text>
          </g>
          <g data-key="returnTemp" class="clickable" tabindex="0" role="button" aria-label="Rücklauftemperatur Details">
            <text x="473" y="176" text-anchor="middle" class="value" id="returnTemp-value">–</text>
          </g>
          <g data-key="room" class="clickable" tabindex="0" role="button" aria-label="Raumklima Details">
            <rect x="495" y="46" width="126" height="111" rx="9" class="device"/>
            <text x="558" y="69" text-anchor="middle" class="label">Heizkreis</text>
            <rect x="517" y="82" width="82" height="38" rx="4" fill="none" stroke="#8895a4" stroke-width="2"/>
            <path d="M529 87 V115 M541 87 V115 M553 87 V115 M565 87 V115 M577 87 V115 M589 87 V115" stroke="#8895a4" stroke-width="3"/>
            <text x="558" y="143" text-anchor="middle" class="value" id="room-value">–</text>
          </g>
          <g data-key="water" class="clickable" tabindex="0" role="button" aria-label="Warmwasser Details">
            <rect x="495" y="206" width="126" height="118" rx="9" class="device"/>
            <rect x="531" y="218" width="54" height="55" rx="12" fill="#b9d1e4" stroke="#7696b0" stroke-width="2"/>
            <path d="M538 250 Q545 245 553 250 T578 250" fill="none" stroke="#fff" stroke-width="2"/>
            <text x="558" y="293" text-anchor="middle" class="label">Warmwasser</text>
            <text x="558" y="313" text-anchor="middle" class="value" id="water-value">–</text>
          </g>
          <text x="24" y="301" class="sub">Außentemperatur</text>
          <text x="24" y="324" class="value" id="outdoor-value">–</text>
          <g data-key="valve" class="clickable" tabindex="0" role="button" aria-label="4-Wege-Ventil Details">
            <text x="205" y="277" class="sub">4-Wege-Ventil</text>
            <text x="205" y="300" class="value" id="valve-value">–</text>
          </g>
        </svg>
        <div class="metrics">
          <button data-key="power"><span>Elektrische Leistung</span><strong id="power-value">–</strong></button>
          <button data-key="thermal"><span>Thermische Leistung</span><strong id="thermal-value">–</strong></button>
          <button data-key="cop"><span>COP (Heizen / WW)</span><strong id="cop-value">–</strong></button>
          <button data-key="delta"><span>ΔT (gemischt)</span><strong id="delta-value">–</strong></button>
          <button data-key="pump"><span>Pumpendrehzahl</span><strong id="pump-value">–</strong></button>
          <button data-key="flow"><span>Volumenstrom</span><strong id="flow-value">–</strong></button>
          <button data-key="compressor"><span>Verdichter</span><strong id="compressor-value">–</strong></button>
          <button data-key="defrost"><span>Abtaustatus</span><strong id="defrost-value">–</strong></button>
        </div>
      </ha-card>`;
    // Detaildialoge werden über die zugeordneten Entitäten geöffnet.
    for (const element of this.shadowRoot.querySelectorAll("[data-key]")) {
      element.addEventListener("click", () => this.openDetails(element.dataset.key));
      if (element.tagName.toLowerCase() !== "button") {
        element.addEventListener("keydown", (event) => {
          if (event.key === "Enter" || event.key === " ") {
            event.preventDefault();
            this.openDetails(element.dataset.key);
          }
        });
      }
    }
    this.update();
  }

  /** Receive updated Home Assistant states without rebuilding the diagram. */
  set hass(hass) {
    this._hass = hass;
    this.update();
  }

  /** Return the configured state object, if the entity exists. */
  entity(key) {
    return this._hass?.states[this.config?.entities[key]];
  }

  /** Return a raw state, including enum values used by the integration. */
  state(key) {
    return this.entity(key)?.state;
  }

  /** Convert a finite numeric state, preserving missing and invalid readings. */
  number(key) {
    const value = this.state(key);
    if (value == null || value.trim() === "") return null;
    const number = Number(value);
    return Number.isFinite(number) ? number : null;
  }

  /** Use the Home Assistant unit and format numeric readings for the dashboard. */
  display(key) {
    const entity = this.entity(key);
    const value = this.number(key);
    if (value !== null) {
      const unit = entity.attributes.unit_of_measurement ?? "";
      return `${value.toLocaleString("de-DE", { maximumFractionDigits: 2 })}${unit ? " " + unit : ""}`;
    }
    if (!entity || ["unknown", "unavailable"].includes(entity.state)) return "–";
    return this._hass.formatEntityState?.(entity) ??
      ({ on: "An", off: "Aus" }[entity.state] ?? entity.state);
  }

  /** Open the standard Home Assistant details dialog for an existing entity. */
  openDetails(key) {
    const entity = this.entity(key);
    if (entity) {
      this.dispatchEvent(new CustomEvent("hass-more-info", {
        detail: { entityId: this.config.entities[key] },
        bubbles: true,
        composed: true,
      }));
    }
  }

  /** Select the reported operating mode; alarms and defrost take precedence. */
  mode() {
    const operating = this.state("operating");
    const detail = this.state("operationDetail");
    if (this.state("fault") === "on" || operating === "fault" || detail === "alarm") {
      return ["fault", "Störung"];
    }
    if (this.state("defrost") === "on" || ["defrosting", "defrost_buffer"].includes(operating) || detail === "defrosting") {
      return ["defrost", "❄ Abtauen"];
    }
    if (operating === "dhw_buffer") return ["dhw", "Warmwasser"];
    if (operating === "cooling") return ["cooling", "Kühlen"];
    if (operating === "heating") return ["heating", "Heizen"];
    if (["standby", "ready"].includes(operating)) return ["idle", "Bereit / Standby"];
    return ["idle", operating && !["unknown", "unavailable"].includes(operating)
      ? this.display("operating") : "Unbekannt"];
  }

  /** Update a pipe colour and its independent flow animation. */
  pipe(id, color, running) {
    this.shadowRoot.getElementById(id).setAttribute("class", `pipe ${color}`);
    this.shadowRoot.getElementById(id + "-flow").classList.toggle("running", running);
  }

  /** Refresh readings and animate only on the basis of valid reported states. */
  update() {
    if (!this.config || !this._hass) return;
    const root = this.shadowRoot;
    const [mode, label] = this.mode();
    const status = root.getElementById("status");
    status.className = `status ${mode}`;
    status.textContent = label;
    // Eine Pumpendrehzahl allein belegt keinen Durchfluss. Bei fehlenden
    // Messwerten oder einem Volumenstrom von null bleiben die Leitungen grau.
    const running = (this.number("pump") ?? 0) > 0 &&
      (this.number("flow") ?? 0) > 0;
    const heating = running && ["heating", "cooling"].includes(mode);
    const dhw = running && mode === "dhw";
    const supply = mode === "cooling" ? "cold" : "warm";
    const returning = mode === "cooling" ? "warm" : "cold";
    this.pipe("supply", heating || dhw ? supply : "", heating || dhw);
    this.pipe("return", heating || dhw ? returning : "", heating || dhw);
    this.pipe("hc-supply", heating ? supply : "", heating);
    this.pipe("hc-return", heating ? returning : "", heating);
    this.pipe("dhw-supply", dhw ? "warm" : "", dhw);
    this.pipe("dhw-return", dhw ? "cold" : "", dhw);
    root.getElementById("fan").classList.toggle("running", this.state("fan") === "on");
    for (const key of ["fan", "frequency", "flowTemp", "returnTemp", "room", "water",
      "outdoor", "valve", "power", "thermal", "cop", "delta", "pump", "flow", "compressor", "defrost"]) {
      root.getElementById(key + "-value").textContent = this.display(key);
    }
    root.getElementById("pump-diagram-value").textContent = this.display("pump");
    for (const button of root.querySelectorAll("button[data-key]")) {
      button.disabled = !this.entity(button.dataset.key);
    }
  }

  /** Estimate the height for masonry layouts. */
  getCardSize() {
    return 8;
  }

  /** Allow the complete diagram and readings to determine the grid height. */
  getGridOptions() {
    return { columns: 12, rows: "auto", min_columns: 12 };
  }
}

if (!customElements.get("remko-system-card")) {
  customElements.define("remko-system-card", RemkoSystemCard);
}
