import { redact, rehydrate } from "../extension/engine/redactor.js";
import { processBrowserFile } from "../extension/engine/file_airlock.js";

const SAMPLE_LEAK = [
  "Müşteri: Acme Holding A.Ş.",
  "AWS_ACCESS_KEY_ID=AKIAIOSFODNN7EXAMPLE",
  "OPENAI_API_KEY=sk-proj-TestKey1234567890abcdefghij",
  "IBAN: TR330006100519786457841326",
  "Kart: 4111 1111 1111 1111",
  "TCKN: 10000000146 | İletişim: dev@acme.io",
].join("\n");

let lastVault = {};
let lastMasked = "";

document.addEventListener("DOMContentLoaded", () => {
  const btnTheme = document.getElementById("btn-theme");
  const btnSample = document.getElementById("btn-sample");
  const btnMask = document.getElementById("btn-mask");
  const btnRehydrate = document.getElementById("btn-rehydrate");
  const txtInput = document.getElementById("txt-input");
  const selMode = document.getElementById("sel-mode");
  const statSummary = document.getElementById("stat-summary");
  const outMasked = document.getElementById("out-masked");
  const outRehydrated = document.getElementById("out-rehydrated");
  const inpFile = document.getElementById("inp-file");
  const outFile = document.getElementById("out-file");
  const lnkDownload = document.getElementById("lnk-download");

  btnTheme.addEventListener("click", () => {
    const cur = document.documentElement.getAttribute("data-theme");
    document.documentElement.setAttribute("data-theme", cur === "dark" ? "light" : "dark");
  });

  function runMask() {
    const res = redact(txtInput.value || "", { mode: selMode.value });
    lastVault = res.vaultEntries;
    lastMasked = res.maskedText;
    outMasked.textContent = res.maskedText || "(boş)";
    outRehydrated.hidden = true;
    statSummary.textContent = `${res.stats.totalFindings} bulgu • ${res.stats.durationMs} ms`;
    statSummary.className = res.stats.totalFindings > 0 ? "md-pill warn" : "md-pill";
  }

  btnSample.addEventListener("click", () => {
    txtInput.value = SAMPLE_LEAK;
    runMask();
  });

  btnMask.addEventListener("click", runMask);

  btnRehydrate.addEventListener("click", () => {
    if (!lastMasked) return;
    const simulatedAiReply = `AI Yanıtı (Yerel Geri Açıldı):\n${rehydrate(lastMasked, lastVault)}`;
    outRehydrated.hidden = false;
    outRehydrated.textContent = simulatedAiReply;
  });

  async function handleFile(file) {
    if (!file) return;
    const res = await processBrowserFile(file, { mode: selMode.value });
    outFile.hidden = false;
    outFile.textContent = `[${res.status}] ${res.message} (Bulgu: ${res.findings.length})`;
    if (res.safeToUpload && res.cleanFile) {
      const url = URL.createObjectURL(res.cleanFile);
      lnkDownload.href = url;
      lnkDownload.download = `clean_${file.name}`;
      lnkDownload.textContent = `Temizlenmiş ${file.name} İndir`;
      lnkDownload.hidden = false;
    } else {
      lnkDownload.hidden = true;
    }
  }

  inpFile.addEventListener("change", () => handleFile(inpFile.files?.[0]));
});
