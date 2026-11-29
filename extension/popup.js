const DEFAULT_USER_ID = "siddharth_01";
const DEFAULT_API_BASE = "http://127.0.0.1:8000";

const userIdInput = document.getElementById("userIdInput");
const apiBaseInput = document.getElementById("apiBaseInput");
const healthBadge = document.getElementById("healthBadge");
const saveSettingsBtn = document.getElementById("saveSettingsBtn");
const recordBtn = document.getElementById("recordBtn");
const loadProfileBtn = document.getElementById("loadProfileBtn");
const transcriptInput = document.getElementById("transcriptInput");
const onboardTextBtn = document.getElementById("onboardTextBtn");
const profileCard = document.getElementById("profileCard");
const profilePreview = document.getElementById("profilePreview");
const statusMsg = document.getElementById("statusMsg");

let mediaRecorder = null;
let audioChunks = [];

function setStatus(msg) {
  statusMsg.textContent = msg;
}

async function getConfig() {
  const stored = await chrome.storage.local.get(["userId", "apiBase"]);
  return {
    userId: stored.userId || DEFAULT_USER_ID,
    apiBase: (stored.apiBase || DEFAULT_API_BASE).replace(/\/+$/, ""),
  };
}

async function checkHealth(apiBase) {
  try {
    const res = await fetch(`${apiBase}/health`);
    if (res.ok) {
      healthBadge.textContent = "API Online";
      healthBadge.className = "badge badge-ok";
      return;
    }
  } catch {
    // ignore
  }
  healthBadge.textContent = "API Offline";
  healthBadge.className = "badge badge-warn";
}

function renderProfile(profile) {
  profileCard.classList.remove("hidden");
  profilePreview.textContent = JSON.stringify(profile, null, 2);
}

async function init() {
  const { userId, apiBase } = await getConfig();
  userIdInput.value = userId;
  apiBaseInput.value = apiBase;
  await checkHealth(apiBase);
}

saveSettingsBtn.addEventListener("click", async () => {
  const userId = userIdInput.value.trim() || DEFAULT_USER_ID;
  const apiBase = (apiBaseInput.value.trim() || DEFAULT_API_BASE).replace(/\/+$/, "");
  await chrome.storage.local.set({ userId, apiBase });
  await checkHealth(apiBase);
  setStatus("Settings saved.");
});

loadProfileBtn.addEventListener("click", async () => {
  const { userId, apiBase } = await getConfig();
  setStatus("Loading profile...");
  try {
    const res = await fetch(`${apiBase}/api/v1/profile/${encodeURIComponent(userId)}`);
    if (!res.ok) {
      setStatus("Profile not found yet. Onboard with voice or text first.");
      return;
    }
    const data = await res.json();
    renderProfile(data.profile);
    setStatus("Profile loaded.");
  } catch (err) {
    setStatus(`Error: ${err.message}`);
  }
});

onboardTextBtn.addEventListener("click", async () => {
  const { userId, apiBase } = await getConfig();
  const transcript = transcriptInput.value.trim();
  if (transcript.length < 10) {
    setStatus("Please enter at least 10 characters.");
    return;
  }
  setStatus("Building structured profile...");
  try {
    const res = await fetch(`${apiBase}/api/v1/onboard/text`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ user_id: userId, language_hint: "hinglish", transcript }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Onboarding failed");
    renderProfile(data.profile);
    setStatus(`Profile saved (${data.extraction_latency_ms}ms).`);
  } catch (err) {
    setStatus(`Error: ${err.message}`);
  }
});

recordBtn.addEventListener("click", async () => {
  if (mediaRecorder && mediaRecorder.state === "recording") {
    mediaRecorder.stop();
    recordBtn.textContent = "Start Mic";
    recordBtn.classList.remove("recording");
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
      formData.append("language_hint", "hinglish");
      formData.append("audio", blob, "onboarding.webm");

      setStatus("Transcribing & extracting profile...");
      try {
        const res = await fetch(`${apiBase}/api/v1/onboard/voice`, {
          method: "POST",
          body: formData,
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Voice onboarding failed");
        transcriptInput.value = data.transcript;
        renderProfile(data.profile);
        setStatus(`Onboarded via ${data.asr_provider} (${data.asr_latency_ms}ms).`);
      } catch (err) {
        setStatus(`Error: ${err.message}`);
      }
    };

    mediaRecorder.start();
    recordBtn.textContent = "Stop & Process";
    recordBtn.classList.add("recording");
    setStatus("Recording... speak naturally in Hinglish/English.");
  } catch (err) {
    setStatus(`Mic error: ${err.message}`);
  }
});

init();
