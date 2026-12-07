(() => {
  "use strict";

  const pathParts = window.location.pathname.split("/").filter(Boolean);
  const role = pathParts[1] === "women" ? "women" : "men";
  const urlParams = new URLSearchParams(window.location.search);
  const pairCode = urlParams.get("pair") || "";

  const partnerAvatar = document.getElementById("partnerAvatar");
  const partnerName = document.getElementById("partnerName");
  const partnerStatus = document.getElementById("partnerStatus");
  const myAliasChip = document.getElementById("myAliasChip");
  const messagesArea = document.getElementById("messagesArea");
  const safetyToast = document.getElementById("safetyToast");
  const composerForm = document.getElementById("composerForm");
  const msgInput = document.getElementById("msgInput");
  const sendBtn = document.getElementById("sendBtn");
  const pickerToggleBtn = document.getElementById("pickerToggleBtn");
  const mediaDrawer = document.getElementById("mediaDrawer");
  const mediaFilterBar = document.getElementById("mediaFilterBar");
  const mediaSearchInput = document.getElementById("mediaSearchInput");
  const categoryChips = document.getElementById("categoryChips");
  const mediaScroll = document.getElementById("mediaScroll");
  const mediaGrid = document.getElementById("mediaGrid");
  const loadMoreBtn = document.getElementById("loadMoreBtn");
  const tabEmojis = document.getElementById("tabEmojis");
  const tabStickers = document.getElementById("tabStickers");
  const tabGifs = document.getElementById("tabGifs");
  const closeDrawerBtn = document.getElementById("closeDrawerBtn");
  const nextBtn = document.getElementById("nextBtn");
  const reportBtn = document.getElementById("reportBtn");
  const clearBtn = document.getElementById("clearBtn");

  let ws = null;
  let canCompose = false;
  let matched = false;
  let typingTimer = null;
  let isCurrentlyTyping = false;
  let toastTimer = null;
  let msgCounter = 0;
  let keepAliveTimer = null;

  const sentStatusMap = new Map();
  const unseenIncomingIds = [];

  let activeTab = "emojis"; // "emojis" | "sticker" | "gif"
  let activeCategory = "All";
  let searchQuery = "";
  let currentOffset = 0;
  let hasMore = false;
  let emojiGroups = [];
  let categories = ["All"];
  let searchTimer = null;

  function showToast(message) {
    safetyToast.textContent = message;
    safetyToast.classList.add("visible");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
      safetyToast.classList.remove("visible");
    }, 3800);
  }

  function formatTime(isoString) {
    const dt = isoString ? new Date(isoString) : new Date();
    return dt.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  }

  function scrollToBottom() {
    messagesArea.scrollTop = messagesArea.scrollHeight;
  }

  function appendSystemPill(text, warn = false) {
    const div = document.createElement("div");
    div.className = warn ? "system-pill warn" : "system-pill";
    div.textContent = text;
    messagesArea.appendChild(div);
    scrollToBottom();
  }

  function appendBubble({ kind = "message", text = "", url = "", label = "", direction, clientId = null, isoTime = null }) {
    const row = document.createElement("div");
    row.className = `msg-row ${direction}`;

    const bubble = document.createElement("div");
    bubble.className = kind === "message" ? "bubble" : "bubble media-bubble";

    if (kind === "message") {
      const body = document.createElement("div");
      body.className = "bubble-text";
      body.textContent = text;
      bubble.appendChild(body);
    } else {
      const img = document.createElement("img");
      img.className = "media-asset";
      img.src = url;
      img.alt = label || kind;
      img.loading = "lazy";
      bubble.appendChild(img);
    }

    const meta = document.createElement("div");
    meta.className = "bubble-meta";

    const timeSpan = document.createElement("span");
    timeSpan.textContent = formatTime(isoTime);
    meta.appendChild(timeSpan);

    if (direction === "out") {
      const statusEl = document.createElement("span");
      statusEl.className = "seen-status";
      statusEl.title = "Sent (waiting to be seen)";
      statusEl.textContent = "•";
      meta.appendChild(statusEl);
      if (clientId) {
        sentStatusMap.set(clientId, statusEl);
      }
    }

    bubble.appendChild(meta);
    row.appendChild(bubble);
    messagesArea.appendChild(row);
    scrollToBottom();
  }

  function markMessagesSeen(msgIds) {
    if (!Array.isArray(msgIds)) return;
    for (const id of msgIds) {
      const statusEl = sentStatusMap.get(id);
      if (statusEl) {
        statusEl.textContent = "⚡";
        statusEl.title = "Seen by the other bottle";
        statusEl.classList.add("thunder");
      }
    }
  }

  function flushSeenReceipts() {
    if (document.hidden || !ws || ws.readyState !== WebSocket.OPEN || !matched) return;
    if (unseenIncomingIds.length === 0) return;
    const ids = unseenIncomingIds.splice(0, unseenIncomingIds.length);
    ws.send(JSON.stringify({ type: "seen", msg_ids: ids }));
  }

  function handleIncomingAck(msgId) {
    if (!msgId) return;
    if (!document.hidden && ws && ws.readyState === WebSocket.OPEN && matched) {
      ws.send(JSON.stringify({ type: "seen", msg_ids: [msgId] }));
    } else {
      unseenIncomingIds.push(msgId);
    }
  }

  function setComposeEnabled(enabled, placeholder) {
    canCompose = enabled;
    msgInput.disabled = !enabled;
    sendBtn.disabled = !enabled;
    pickerToggleBtn.disabled = !enabled;
    if (placeholder) {
      msgInput.placeholder = placeholder;
    }
    if (!enabled) {
      mediaDrawer.hidden = true;
    }
  }

  function setMatchedState(isMatched, partnerAlias = "", partnerRole = "") {
    matched = isMatched;
    if (isMatched) {
      partnerName.textContent = partnerAlias;
      partnerStatus.textContent = "online • seen uses ⚡";
      partnerStatus.classList.add("online");
      partnerAvatar.textContent = partnerRole === "women" ? "W" : "M";
      partnerAvatar.className = `avatar-circle ${partnerRole}`;
      setComposeEnabled(true, "Type an anonymous message...");
    } else {
      partnerStatus.classList.remove("online");
      partnerAvatar.textContent = "?";
      partnerAvatar.className = "avatar-circle";
    }
  }

  function clearConversationUI(noticeText) {
    sentStatusMap.clear();
    unseenIncomingIds.length = 0;
    messagesArea.replaceChildren();
    if (noticeText) {
      appendSystemPill(noticeText);
    }
  }

  function insertEmojiAtCursor(emoji) {
    if (!canCompose) return;
    const start = msgInput.selectionStart ?? msgInput.value.length;
    const end = msgInput.selectionEnd ?? msgInput.value.length;
    const before = msgInput.value.slice(0, start);
    const after = msgInput.value.slice(end);
    msgInput.value = `${before}${emoji}${after}`;
    const nextPos = start + emoji.length;
    msgInput.focus();
    msgInput.setSelectionRange(nextPos, nextPos);
    msgInput.style.height = "auto";
    msgInput.style.height = `${Math.min(msgInput.scrollHeight, 110)}px`;
  }

  function renderCategoryChips() {
    categoryChips.replaceChildren();
    for (const cat of categories) {
      const chip = document.createElement("button");
      chip.type = "button";
      chip.className = cat === activeCategory ? "cat-chip active" : "cat-chip";
      chip.textContent = cat;
      chip.addEventListener("click", () => {
        activeCategory = cat;
        renderCategoryChips();
        fetchMediaPage(true);
      });
      categoryChips.appendChild(chip);
    }
  }

  function renderEmojiDrawer() {
    mediaFilterBar.hidden = true;
    loadMoreBtn.hidden = true;
    mediaGrid.className = "media-grid emoji-mode";
    mediaGrid.replaceChildren();

    for (const grp of emojiGroups) {
      const section = document.createElement("div");
      const title = document.createElement("div");
      title.className = "emoji-section-title";
      title.textContent = grp.name;
      section.appendChild(title);

      const list = document.createElement("div");
      list.className = "emoji-list";
      for (const em of grp.emojis) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "emoji-btn";
        btn.textContent = em;
        btn.addEventListener("click", () => insertEmojiAtCursor(em));
        list.appendChild(btn);
      }
      section.appendChild(list);
      mediaGrid.appendChild(section);
    }
  }

  async function fetchMediaPage(reset = true) {
    if (activeTab === "emojis") {
      renderEmojiDrawer();
      return;
    }

    mediaFilterBar.hidden = false;
    mediaGrid.className = "media-grid";
    if (reset) {
      currentOffset = 0;
      mediaGrid.replaceChildren();
      mediaScroll.scrollTop = 0;
    }

    const params = new URLSearchParams({
      kind: activeTab,
      category: activeCategory,
      q: searchQuery,
      offset: String(currentOffset),
      limit: "48",
    });

    try {
      const res = await fetch(`/api/media-catalog?${params.toString()}`);
      if (!res.ok) return;
      const data = await res.json();

      if (data.categories) {
        categories = data.categories;
        if (categoryChips.childElementCount === 0) renderCategoryChips();
      }
      if (data.emoji_groups && emojiGroups.length === 0) {
        emojiGroups = data.emoji_groups;
      }
      if (typeof data.total_stickers === "number") {
        tabStickers.textContent = `Stickers (${data.total_stickers.toLocaleString()})`;
      }
      if (typeof data.total_gifs === "number") {
        tabGifs.textContent = `GIFs (${data.total_gifs.toLocaleString()})`;
      }

      for (const item of data.items) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "media-tile";
        btn.title = item.label;

        const img = document.createElement("img");
        img.src = item.url;
        img.alt = item.label;
        img.loading = "lazy";
        btn.appendChild(img);

        btn.addEventListener("click", () => sendMedia(activeTab, item));
        mediaGrid.appendChild(btn);
      }

      if (data.items.length === 0 && reset) {
        const empty = document.createElement("div");
        empty.className = "system-pill";
        empty.textContent = "No matching expressions found. Try another keyword!";
        mediaGrid.appendChild(empty);
      }

      currentOffset += data.items.length;
      hasMore = Boolean(data.has_more);
      loadMoreBtn.hidden = !hasMore;
    } catch {
      // Ignore transient network errors
    }
  }

  async function initCatalog() {
    try {
      const res = await fetch("/api/media-catalog?kind=sticker&limit=1");
      if (res.ok) {
        const data = await res.json();
        categories = data.categories || categories;
        emojiGroups = data.emoji_groups || [];
        if (typeof data.total_stickers === "number") {
          tabStickers.textContent = `Stickers (${data.total_stickers.toLocaleString()})`;
        }
        if (typeof data.total_gifs === "number") {
          tabGifs.textContent = `GIFs (${data.total_gifs.toLocaleString()})`;
        }
        renderCategoryChips();
        renderEmojiDrawer();
      }
    } catch {
      // Ignore transient network errors
    }
  }

  function switchTab(nextTab) {
    activeTab = nextTab;
    tabEmojis.classList.toggle("active", nextTab === "emojis");
    tabStickers.classList.toggle("active", nextTab === "sticker");
    tabGifs.classList.toggle("active", nextTab === "gif");
    fetchMediaPage(true);
  }

  function nextClientId() {
    msgCounter += 1;
    return `m_${Date.now()}_${msgCounter}`;
  }

  function sendMedia(kind, item) {
    if (!ws || ws.readyState !== WebSocket.OPEN || !canCompose) return;
    const clientId = nextClientId();
    appendBubble({
      kind,
      url: item.url,
      label: item.label,
      direction: "out",
      clientId,
    });
    ws.send(JSON.stringify({ type: kind, id: item.id, client_id: clientId }));
    mediaDrawer.hidden = true;
  }

  function connect() {
    const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
    const params = new URLSearchParams({ role });
    if (pairCode) {
      params.set("pair", pairCode);
    }
    const wsUrl = `${proto}//${window.location.host}/ws?${params.toString()}`;
    ws = new WebSocket(wsUrl);

    ws.addEventListener("open", () => {
      partnerStatus.textContent = "connected anonymously";
      clearInterval(keepAliveTimer);
      keepAliveTimer = setInterval(() => {
        if (ws && ws.readyState === WebSocket.OPEN) {
          ws.send(JSON.stringify({ type: "ping" }));
        }
      }, 25000);
    });

    ws.addEventListener("message", (event) => {
      let data;
      try {
        data = JSON.parse(event.data);
      } catch {
        return;
      }

      switch (data.type) {
        case "session": {
          myAliasChip.textContent = data.alias;
          setComposeEnabled(true, "Message now (delivers as soon as match joins)...");
          break;
        }
        case "waiting": {
          const target = data.waiting_for === "women" ? "Women Bottle" : "Men Bottle";
          setMatchedState(false);
          setComposeEnabled(true, `Text first — waiting for ${target}...`);
          partnerName.textContent = `Waiting for ${target}...`;
          partnerStatus.textContent = data.pair_code
            ? `Private Pair Code: ${data.pair_code} • you can text now`
            : "You can text now • delivers when match joins";
          appendSystemPill(
            data.pair_code
              ? `Waiting for ${target} (${data.pair_code}). Feel free to send text, emojis, stickers, or GIFs now!`
              : `Waiting for ${target} scan. You can already send text, emojis, stickers, or GIFs — they'll deliver instantly on match!`
          );
          break;
        }
        case "matched": {
          setMatchedState(true, data.partner_alias, data.partner_role);
          appendSystemPill(
            `Connected to ${data.partner_alias}! When they see a message, you'll see a ⚡ mark.`
          );
          flushSeenReceipts();
          break;
        }
        case "message": {
          partnerStatus.textContent = "online • seen uses ⚡";
          appendBubble({
            kind: "message",
            text: data.text,
            direction: "in",
            isoTime: data.timestamp,
          });
          handleIncomingAck(data.msg_id);
          break;
        }
        case "sticker":
        case "gif": {
          partnerStatus.textContent = "online • seen uses ⚡";
          appendBubble({
            kind: data.type,
            url: data.url,
            label: data.label,
            direction: "in",
            isoTime: data.timestamp,
          });
          handleIncomingAck(data.msg_id);
          break;
        }
        case "delivered": {
          const statusEl = sentStatusMap.get(data.client_id);
          if (statusEl && !statusEl.classList.contains("thunder")) {
            statusEl.textContent = data.queued ? "⏳" : "•";
            statusEl.title = data.queued
              ? "Queued — will deliver when the other bottle scans"
              : "Delivered — waiting to be seen";
          }
          break;
        }
        case "seen": {
          markMessagesSeen(data.msg_ids);
          break;
        }
        case "typing": {
          if (matched) {
            partnerStatus.textContent = data.is_typing ? "typing..." : "online • seen uses ⚡";
          }
          break;
        }
        case "partner_left": {
          setMatchedState(false);
          setComposeEnabled(false, "Chat ended — tap Next to match again");
          partnerName.textContent = "Chat Ended";
          partnerStatus.textContent = "tap Next to match again";
          appendSystemPill(data.reason || "The other bottle left. Chat wiped.", true);
          break;
        }
        case "blocked": {
          showToast(data.reason || "Message blocked by safety rules.");
          break;
        }
        case "system_notice": {
          appendSystemPill(data.text, true);
          break;
        }
        default:
          break;
      }
    });

    ws.addEventListener("close", () => {
      clearInterval(keepAliveTimer);
      setMatchedState(false);
      setComposeEnabled(false, "Reconnecting...");
      partnerName.textContent = "Disconnected";
      partnerStatus.textContent = "reconnecting...";
      setTimeout(connect, 2500);
    });
  }

  function sendTyping(flag) {
    if (!ws || ws.readyState !== WebSocket.OPEN || !matched) return;
    if (isCurrentlyTyping === flag) return;
    isCurrentlyTyping = flag;
    ws.send(JSON.stringify({ type: "typing", is_typing: flag }));
  }

  function submitMessage() {
    if (!ws || ws.readyState !== WebSocket.OPEN || !canCompose) return;
    const text = msgInput.value.trim();
    if (!text) return;

    const clientId = nextClientId();
    appendBubble({ kind: "message", text, direction: "out", clientId });

    ws.send(
      JSON.stringify({
        type: "message",
        text,
        client_id: clientId,
      })
    );

    msgInput.value = "";
    msgInput.style.height = "auto";
    sendTyping(false);
  }

  composerForm.addEventListener("submit", (e) => {
    e.preventDefault();
    submitMessage();
  });

  msgInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      submitMessage();
    }
  });

  msgInput.addEventListener("input", () => {
    msgInput.style.height = "auto";
    msgInput.style.height = `${Math.min(msgInput.scrollHeight, 110)}px`;
    sendTyping(true);
    clearTimeout(typingTimer);
    typingTimer = setTimeout(() => sendTyping(false), 1200);
  });

  pickerToggleBtn.addEventListener("click", () => {
    mediaDrawer.hidden = !mediaDrawer.hidden;
  });

  closeDrawerBtn.addEventListener("click", () => {
    mediaDrawer.hidden = true;
  });

  tabEmojis.addEventListener("click", () => switchTab("emojis"));
  tabStickers.addEventListener("click", () => switchTab("sticker"));
  tabGifs.addEventListener("click", () => switchTab("gif"));

  loadMoreBtn.addEventListener("click", () => {
    if (hasMore) fetchMediaPage(false);
  });

  mediaSearchInput.addEventListener("input", () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => {
      searchQuery = mediaSearchInput.value.trim();
      fetchMediaPage(true);
    }, 180);
  });

  msgInput.addEventListener("paste", (e) => {
    const items = e.clipboardData ? Array.from(e.clipboardData.items || []) : [];
    const hasMedia =
      (e.clipboardData && e.clipboardData.files && e.clipboardData.files.length > 0) ||
      items.some((item) => item.kind === "file" || item.type.startsWith("image/"));

    if (hasMedia) {
      e.preventDefault();
      showToast("Personal photos and files cannot be pasted. Use the 😊 Emojis, Stickers & GIFs button!");
    }
  });

  const chatShell = document.getElementById("chatShell");
  ["dragenter", "dragover", "drop"].forEach((evtName) => {
    chatShell.addEventListener(evtName, (e) => {
      e.preventDefault();
      e.stopPropagation();
      if (evtName === "drop") {
        showToast("File uploads are disabled. Use the built-in Stickers & GIFs picker!");
      }
    });
  });

  document.addEventListener("visibilitychange", flushSeenReceipts);
  window.addEventListener("focus", flushSeenReceipts);

  nextBtn.addEventListener("click", () => {
    if (!ws || ws.readyState !== WebSocket.OPEN) return;
    clearConversationUI("Chat wiped. Searching for a new bottle match...");
    setMatchedState(false);
    ws.send(JSON.stringify({ type: "next_match" }));
  });

  reportBtn.addEventListener("click", () => {
    if (!ws || ws.readyState !== WebSocket.OPEN) return;
    clearConversationUI("Session reported and permanently separated. Chat wiped.");
    setMatchedState(false);
    ws.send(JSON.stringify({ type: "report" }));
  });

  clearBtn.addEventListener("click", () => {
    clearConversationUI("Messages cleared from your screen.");
  });

  initCatalog();
  connect();
})();
