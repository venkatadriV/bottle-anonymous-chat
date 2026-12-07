(() => {
  "use strict";

  const baseUrlInput = document.getElementById("baseUrlInput");
  const pairCodeInput = document.getElementById("pairCodeInput");
  const refreshQrBtn = document.getElementById("refreshQrBtn");

  const menQrImg = document.getElementById("menQrImg");
  const womenQrImg = document.getElementById("womenQrImg");
  const menQrUrl = document.getElementById("menQrUrl");
  const womenQrUrl = document.getElementById("womenQrUrl");

  const menDownloadQr = document.getElementById("menDownloadQr");
  const womenDownloadQr = document.getElementById("womenDownloadQr");
  const menDownloadCard = document.getElementById("menDownloadCard");
  const womenDownloadCard = document.getElementById("womenDownloadCard");
  const menTestLink = document.getElementById("menTestLink");
  const womenTestLink = document.getElementById("womenTestLink");

  function sanitizePair(raw) {
    return raw.trim().replace(/[^A-Za-z0-9_-]/g, "").slice(0, 24).toUpperCase();
  }

  function updateQrs() {
    const base = baseUrlInput.value.trim().replace(/\/+$/, "") || window.location.origin;
    const pair = sanitizePair(pairCodeInput.value);
    const cacheBust = Date.now();

    for (const role of ["men", "women"]) {
      const scanUrl = pair ? `${base}/scan/${role}?pair=${encodeURIComponent(pair)}` : `${base}/scan/${role}`;
      const apiParams = new URLSearchParams({ base_url: base, t: String(cacheBust) });
      if (pair) apiParams.set("pair", pair);

      const qrSrc = `/api/qr/${role}?${apiParams.toString()}`;
      const cardSrc = `/api/qr-card/${role}?${apiParams.toString()}`;

      if (role === "men") {
        menQrImg.src = qrSrc;
        menQrUrl.textContent = scanUrl;
        menDownloadQr.href = qrSrc;
        menDownloadCard.href = cardSrc;
        menTestLink.href = `/scan/men${pair ? `?pair=${encodeURIComponent(pair)}` : ""}`;
      } else {
        womenQrImg.src = qrSrc;
        womenQrUrl.textContent = scanUrl;
        womenDownloadQr.href = qrSrc;
        womenDownloadCard.href = cardSrc;
        womenTestLink.href = `/scan/women${pair ? `?pair=${encodeURIComponent(pair)}` : ""}`;
      }
    }
  }

  async function init() {
    let defaultBase = window.location.origin;
    try {
      const res = await fetch("/api/health");
      if (res.ok) {
        const data = await res.json();
        const isLoopback = ["localhost", "127.0.0.1"].includes(window.location.hostname);
        if (isLoopback && data.lan_ip && data.lan_ip !== "127.0.0.1") {
          const portPart = window.location.port ? `:${window.location.port}` : "";
          defaultBase = `${window.location.protocol}//${data.lan_ip}${portPart}`;
        }
      }
    } catch {
      // Fallback to window.location.origin
    }

    baseUrlInput.value = defaultBase;
    updateQrs();
  }

  refreshQrBtn.addEventListener("click", updateQrs);
  baseUrlInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter") updateQrs();
  });
  pairCodeInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter") updateQrs();
  });

  init();
})();
