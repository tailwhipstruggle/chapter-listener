"use strict";

const players = [...document.querySelectorAll("audio")];
const chapters = new Map(players
  .filter(player => player.getAttribute("src").startsWith("chapters/"))
  .map(player => [player.getAttribute("src"), player]));
const resume = document.getElementById("resume-book");
const storageKey = "chapter-listener:" + document.body.dataset.library;
let state = {positions: {}}, lastWrite = 0;
try { state = JSON.parse(localStorage.getItem(storageKey)) || state; } catch {}

function updateResume() {
  const player = chapters.get(state.active);
  const at = Math.floor(state.positions[state.active] || 0);
  document.getElementById("resume-row").hidden = !player || at <= 0;
  if (player && at > 0) {
    const title = player.closest("section").querySelector("h2").textContent;
    resume.textContent = "Resume " + title + " · " + Math.floor(at / 60) + ":" + String(at % 60).padStart(2, "0");
  }
}

function store(player) {
  const chapter = player.getAttribute("src");
  if (!chapters.has(chapter) || state.active !== chapter || !player.readyState) return;
  state.positions[chapter] = player.ended ? 0 : player.currentTime;
  try { localStorage.setItem(storageKey, JSON.stringify(state)); } catch {}
  updateResume();
}

for (const player of players) {
  const chapter = player.getAttribute("src");
  player.addEventListener("loadedmetadata", () => {
    const saved = state.positions[chapter];
    if (saved > 0 && saved < player.duration - .3) player.currentTime = saved;
  });
  player.addEventListener("play", () => {
    for (const other of players) if (other !== player) other.pause();
    if (chapters.has(chapter)) { state.active = chapter; store(player); }
  });
  player.addEventListener("timeupdate", () => {
    if (!player.paused && Date.now() - lastWrite > 1500) { store(player); lastWrite = Date.now(); }
  });
  player.addEventListener("pause", () => store(player));
  player.addEventListener("ended", () => store(player));
}

window.addEventListener("pagehide", () => {
  const player = chapters.get(state.active);
  if (player) store(player);
});
resume.addEventListener("click", () => {
  const player = chapters.get(state.active);
  if (player) {
    player.play().catch(() => {});
    player.closest("section").scrollIntoView({block: "start"});
  }
});
updateResume();
