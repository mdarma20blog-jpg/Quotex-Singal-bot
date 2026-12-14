const el = id => document.getElementById(id);
const escapeHtml = value => String(value).replace(/[&<>"']/g, ch => ({
  "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"
}[ch]));
async function requestJSON(url, options={}) {
  const response = await fetch(url, options);
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.error || "Request failed");
  return payload;
}
function countdownText() {
  const now = new Date();
  const seconds = 59 - now.getSeconds();
  return `Next minute in 00:${String(seconds).padStart(2,"0")}`;
}
function renderCard(p) {
  const direction = p.direction || "WAIT";
  const css = direction === "CALL" ? "call" : direction === "PUT" ? "put" : "wait";
  const reason = p.reasons?.length ? p.reasons.slice(0,2).join(" · ") : "No qualifying setup / waiting for candle data";
  const price = p.last_close == null ? "—" : Number(p.last_close).toFixed(5);
  return `<article class="signal-card">
    <div class="card-head"><div class="pair-name">${escapeHtml(p.pair)}</div><div class="data-state">${escapeHtml(p.data_mode)}</div></div>
    <div class="signal-line"><div class="signal-word ${css}">${escapeHtml(direction)}</div><div class="score">Score <b>${p.score}</b></div></div>
    <div class="meter"><span style="width:${Math.min(100,p.confidence)}%"></span></div>
    <div class="card-meta"><span>Confidence indicator</span><b>${p.confidence}%</b><span>Last close</span><b>${price}</b>
    <span>Entry window</span><b>${countdownText()}</b><span>Exit estimate</span><b>1 candle</b></div>
    <div class="reason">${escapeHtml(reason)}</div>
  </article>`;
}
async function refresh() {
  try {
    const data = await requestJSON("/api/status");
    el("cards").innerHTML = data.pairs.map(renderCard).join("");
    el("balance").textContent = Number(data.paper.balance).toFixed(2);
    el("trades").textContent = data.paper.trades;
    el("winrate").textContent = `${data.paper.win_rate}%`;
  } catch (error) { el("results").textContent = error.message; }
}
el("uploadForm").addEventListener("submit", async event => {
  event.preventDefault();
  try {
    const data = await requestJSON("/api/upload", {method:"POST", body:new FormData(event.target)});
    el("uploadMessage").textContent = data.message;
    await refresh();
  } catch(error) { el("uploadMessage").textContent = error.message; }
});
el("refresh").addEventListener("click", refresh);
el("backtest").addEventListener("click", async () => {
  try {
    const data = await requestJSON("/api/backtest", {
      method:"POST", body:new URLSearchParams({pair:el("pairSelect").value})
    });
    el("results").textContent = JSON.stringify(data, null, 2);
  } catch(error) { el("results").textContent = error.message; }
});
el("step").addEventListener("click", async () => {
  try {
    const data = await requestJSON("/api/paper/step", {
      method:"POST", headers:{"Content-Type":"application/json"},
      body:JSON.stringify({pair:el("pairSelect").value})
    });
    el("results").textContent = JSON.stringify(data, null, 2);
    await refresh();
  } catch(error) { el("results").textContent = error.message; }
});
el("reset").addEventListener("click", async () => {
  try {
    const data = await requestJSON("/api/paper/reset", {method:"POST"});
    el("results").textContent = JSON.stringify(data, null, 2);
    await refresh();
  } catch(error) { el("results").textContent = error.message; }
});
// Fetch polling refreshes dashboard presentation; it does not create live market data.
refresh();
setInterval(refresh, 5000);
setInterval(() => {
  document.querySelectorAll(".card-meta").forEach(meta => {
    const entry = meta.querySelectorAll("b")[2];
    if (entry) entry.textContent = countdownText();
  });
}, 1000);
