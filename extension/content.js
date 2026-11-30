(() => {
  if (document.getElementById("applybol-shadow-host")) return;

  const DEFAULT_USER_ID = "siddharth_01";
  const DEFAULT_API_BASE = "http://127.0.0.1:8000";

  const host = document.createElement("div");
  host.id = "applybol-shadow-host";
  host.style.position = "fixed";
  host.style.bottom = "20px";
  host.style.right = "20px";
  host.style.zIndex = "2147483647";
  document.documentElement.appendChild(host);

  const shadow = host.attachShadow({ mode: "open" });

  shadow.innerHTML = `
    <style>
      * { box-sizing: border-box; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }
      .fab {
        display: flex; align-items: center; gap: 8px;
        background: #0f172a; color: #f8fafc;
        border: 1.5px solid #38bdf8; border-radius: 999px;
        padding: 10px 16px; font-size: 13px; font-weight: 600;
        cursor: pointer; box-shadow: 0 8px 24px rgba(0,0,0,0.35);
      }
      .fab:hover { background: #1e293b; }
      .dot { width: 9px; height: 9px; border-radius: 50%; background: #38bdf8; }
      .dot.rec { background: #ef4444; animation: pulse 1s infinite; }
      .drawer {
        width: 360px; max-height: 78vh;
        background: #0f172a; color: #f8fafc;
        border: 1px solid #334155; border-radius: 14px;
        box-shadow: 0 16px 40px rgba(0,0,0,0.45);
        display: none; flex-direction: column; overflow: hidden;
        margin-bottom: 10px;
      }
      .drawer.open { display: flex; }
      .drawer-header {
        display: flex; justify-content: space-between; align-items: center;
        padding: 12px 14px; background: #1e293b; border-bottom: 1px solid #334155;
      }
      .title { font-size: 14px; font-weight: 700; color: #38bdf8; }
      .close-btn {
        background: none; border: none; color: #94a3b8; font-size: 16px; cursor: pointer;
      }
      .controls { padding: 10px 14px; display: flex; flex-direction: column; gap: 8px; border-bottom: 1px solid #1e293b; }
      .intent-input {
        width: 100%; background: #1e293b; color: #f8fafc;
        border: 1px solid #334155; border-radius: 8px; padding: 8px; font-size: 12px;
      }
      .btn-row { display: flex; gap: 8px; }
      .btn {
        flex: 1; border: none; border-radius: 8px; padding: 8px 10px;
        font-size: 12px; font-weight: 600; cursor: pointer;
      }
      .btn-mic { background: #ef4444; color: #fff; }
      .btn-map { background: #0ea5e9; color: #0f172a; }
      .btn-fill { background: #10b981; color: #052e16; }
      .results {
        padding: 10px 14px; overflow-y: auto; flex: 1; display: flex; flex-direction: column; gap: 8px;
      }
      .item {
        background: #1e293b; border: 1px solid #334155; border-radius: 8px; padding: 8px;
        display: flex; flex-direction: column; gap: 4px;
      }
      .item-head { display: flex; justify-content: space-between; align-items: center; font-size: 11px; color: #94a3b8; }
      .badge { padding: 2px 6px; border-radius: 999px; font-size: 10px; font-weight: 700; }
      .badge-ml { background: #065f46; color: #6ee7b7; }
      .badge-llm { background: #1d4ed8; color: #bfdbfe; }
      .badge-unmapped { background: #475569; color: #e2e8f0; }
      .item textarea {
        width: 100%; background: #0f172a; color: #f8fafc; border: 1px solid #334155;
        border-radius: 6px; padding: 6px; font-size: 12px; resize: vertical;
      }
      .footer { padding: 10px 14px; border-top: 1px solid #334155; display: flex; flex-direction: column; gap: 6px; }
      .status { font-size: 11px; color: #38bdf8; }
      @keyframes pulse { 0%, 100% { opacity: 1; } 50% { opacity: 0.4; } }
    </style>

    <div id="drawer" class="drawer">
      <div class="drawer-header">
        <span class="title">ApplyBol Copilot</span>
        <button id="closeBtn" class="close-btn" title="Close">✕</button>
      </div>
      <div class="controls">
        <input id="intentInput" class="intent-input" type="text" placeholder="Voice intent: e.g. Tailor PipelineIQ for this backend role" />
        <div class="btn-row">
          <button id="micBtn" class="btn btn-mic">Hold/Tap Mic</button>
          <button id="mapBtn" class="btn btn-map">Scan & Map</button>
        </div>
      </div>
      <div id="results" class="results"></div>
      <div class="footer">
        <button id="fillBtn" class="btn btn-fill" style="display:none;">Fill All Approved</button>
        <div id="status" class="status">Ready on this page.</div>
      </div>
    </div>

    <button id="fab" class="fab">
      <span id="fabDot" class="dot"></span>
      <span>ApplyBol Mic</span>
    </button>
  `;

  const fab = shadow.getElementById("fab");
  const fabDot = shadow.getElementById("fabDot");
  const drawer = shadow.getElementById("drawer");
  const closeBtn = shadow.getElementById("closeBtn");
  const intentInput = shadow.getElementById("intentInput");
  const micBtn = shadow.getElementById("micBtn");
  const mapBtn = shadow.getElementById("mapBtn");
  const fillBtn = shadow.getElementById("fillBtn");
  const resultsEl = shadow.getElementById("results");
  const statusEl = shadow.getElementById("status");

  let scannedElements = new Map();
  let scannedFieldsMeta = [];
  let latestMapped = [];
  let mediaRecorder = null;
  let audioChunks = [];

  async function getConfig() {
    if (typeof chrome !== "undefined" && chrome.storage?.local) {
      const stored = await chrome.storage.local.get(["userId", "apiBase"]);
      return {
        userId: stored.userId || DEFAULT_USER_ID,
        apiBase: (stored.apiBase || DEFAULT_API_BASE).replace(/\/+$/, ""),
      };
    }
    return { userId: DEFAULT_USER_ID, apiBase: DEFAULT_API_BASE };
  }

  function extractLabel(el) {
    if (el.id) {
      const explicit = document.querySelector(`label[for="${CSS.escape(el.id)}"]`);
      if (explicit) return explicit.innerText.trim();
    }
    const parentLabel = el.closest("label");
    if (parentLabel) return parentLabel.innerText.trim();

    const labelledBy = el.getAttribute("aria-labelledby");
    if (labelledBy) {
      const target = document.getElementById(labelledBy);
      if (target) return target.innerText.trim();
    }
    const gFormItem = el.closest('[role="listitem"]');
    if (gFormItem) {
      const heading = gFormItem.querySelector('[role="heading"]');
      if (heading) return heading.innerText.trim();
    }
    return "";
  }

  function scanFormFields() {
    scannedElements.clear();
    const candidates = document.querySelectorAll("input, textarea, select");
    const fields = [];
    let idx = 0;

    candidates.forEach((el) => {
      if (el.closest("#applybol-shadow-host")) return;
      const type = (el.getAttribute("type") || el.tagName).toLowerCase();
      if (["hidden", "submit", "button", "reset", "file", "password", "image"].includes(type)) return;
      if (el.offsetParent === null && type !== "hidden") return;

      const fieldId = el.id || el.name || `applybol_field_${idx++}`;
      scannedElements.set(fieldId, el);

      fields.push({
        field_id: fieldId,
        label: extractLabel(el),
        name: el.getAttribute("name") || "",
        placeholder: el.getAttribute("placeholder") || "",
        aria_label: el.getAttribute("aria-label") || "",
        input_type: el.tagName.toLowerCase() === "textarea" ? "textarea" : type,
        max_length: el.maxLength > 0 ? el.maxLength : null,
      });
    });

    return fields;
  }

  function detectJobTitle() {
    const h1 = document.querySelector("h1");
    return (h1?.innerText || document.title || "").trim().slice(0, 120);
  }

  function setNativeValue(el, value) {
    const proto =
      el.tagName.toLowerCase() === "textarea"
        ? window.HTMLTextAreaElement.prototype
        : window.HTMLInputElement.prototype;
    const setter = Object.getOwnPropertyDescriptor(proto, "value")?.set;
    if (setter) {
      setter.call(el, value);
    } else {
      el.value = value;
    }
    el.dispatchEvent(new Event("input", { bubbles: true }));
    el.dispatchEvent(new Event("change", { bubbles: true }));
  }

  function renderResults(data, fieldsMeta) {
    resultsEl.innerHTML = "";
    scannedFieldsMeta = fieldsMeta;
    latestMapped = (data.results || []).map((r) => ({ ...r, _edited: false }));
    const labelById = Object.fromEntries(fieldsMeta.map((f) => [f.field_id, f.label || f.placeholder || f.field_id]));

    latestMapped.forEach((item, index) => {
      const card = document.createElement("div");
      card.className = "item";

      const badgeClass =
        item.source === "profile_ml" ? "badge-ml" : item.source === "llm_tailored" ? "badge-llm" : "badge-unmapped";
      const badgeLabel =
        item.source === "profile_ml" ? "ML" : item.source === "llm_tailored" ? "AI Tailored" : "Unmapped";

      card.innerHTML = `
        <div class="item-head">
          <span>${labelById[item.field_id] || item.field_id}</span>
          <span class="badge ${badgeClass}">${badgeLabel} (${Math.round(item.confidence * 100)}%)</span>
        </div>
        <textarea rows="${item.source === "llm_tailored" ? 3 : 1}" data-idx="${index}">${item.mapped_value || ""}</textarea>
      `;

      const textarea = card.querySelector("textarea");
      textarea.addEventListener("input", (e) => {
        latestMapped[index].mapped_value = e.target.value;
        latestMapped[index]._edited = true;
      });

      resultsEl.appendChild(card);
    });

    fillBtn.style.display = latestMapped.length > 0 ? "block" : "none";
    statusEl.textContent = `Mapped ${data.mapped_count}/${data.total_fields} fields (${data.mapping_latency_ms}ms).`;
  }

  async function runTextMap() {
    const fields = scanFormFields();
    if (fields.length === 0) {
      statusEl.textContent = "No fillable form fields found on this page.";
      return;
    }
    statusEl.textContent = `Mapping ${fields.length} fields...`;
    try {
      const { userId, apiBase } = await getConfig();
      const res = await fetch(`${apiBase}/api/v1/form/map`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          user_id: userId,
          job_title: detectJobTitle(),
          voice_intent: intentInput.value.trim(),
          fields,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Mapping failed");
      renderResults(data, fields);
    } catch (err) {
      statusEl.textContent = `Error: ${err.message}`;
    }
  }

  fab.addEventListener("click", () => {
    drawer.classList.toggle("open");
  });

  closeBtn.addEventListener("click", () => {
    drawer.classList.remove("open");
  });

  mapBtn.addEventListener("click", runTextMap);

  fillBtn.addEventListener("click", async () => {
    let filled = 0;
    const learnedFields = [];
    const labelById = Object.fromEntries(
      scannedFieldsMeta.map((f) => [f.field_id, f.label || f.placeholder || f.name || f.field_id])
    );

    latestMapped.forEach((item) => {
      if (!item.mapped_value) return;
      const el = scannedElements.get(item.field_id);
      if (el) {
        setNativeValue(el, item.mapped_value);
        filled++;
      }
      if (item._edited || item.source === "unmapped") {
        learnedFields.push({ label: labelById[item.field_id], value: item.mapped_value });
      }
    });

    if (learnedFields.length > 0) {
      try {
        const { userId, apiBase } = await getConfig();
        await fetch(`${apiBase}/api/v1/form/learn`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ user_id: userId, learned_fields: learnedFields }),
        });
        statusEl.textContent = `Filled ${filled} fields & learned ${learnedFields.length} new answer(s)!`;
        return;
      } catch {
        // ignore learn network error and still confirm fill
      }
    }
    statusEl.textContent = `Filled ${filled} fields. Review and submit!`;
  });

  micBtn.addEventListener("click", async () => {
    if (mediaRecorder && mediaRecorder.state === "recording") {
      mediaRecorder.stop();
      micBtn.textContent = "Hold/Tap Mic";
      fabDot.classList.remove("rec");
      return;
    }
    const fields = scanFormFields();
    if (fields.length === 0) {
      statusEl.textContent = "No fillable fields found on this page.";
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      audioChunks = [];
      mediaRecorder = new MediaRecorder(stream);
      mediaRecorder.ondataavailable = (e) => {
        if (e.data.size > 0) audioChunks.push(e.data);
      };
      mediaRecorder.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop());
        const blob = new Blob(audioChunks, { type: "audio/webm" });
        const { userId, apiBase } = await getConfig();
        const formData = new FormData();
        formData.append("user_id", userId);
        formData.append("job_title", detectJobTitle());
        formData.append("fields_json", JSON.stringify(fields));
        formData.append("audio", blob, "intent.webm");

        statusEl.textContent = "Processing voice command & mapping...";
        try {
          const res = await fetch(`${apiBase}/api/v1/form/map-voice`, {
            method: "POST",
            body: formData,
          });
          const data = await res.json();
          if (!res.ok) throw new Error(data.detail || "Voice map failed");
          renderResults(data, fields);
        } catch (err) {
          statusEl.textContent = `Error: ${err.message}`;
        }
      };
      mediaRecorder.start();
      micBtn.textContent = "Stop & Map";
      fabDot.classList.add("rec");
      statusEl.textContent = "Listening... speak your tailoring instruction.";
    } catch (err) {
      statusEl.textContent = `Mic error: ${err.message}`;
    }
  });
})();
