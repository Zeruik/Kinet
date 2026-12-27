const texts = Array.from(document.querySelectorAll("[data-zh]"));
const english = texts.map(node => node.textContent);
const screenImage = document.querySelector("#screen");
let view = "replay", zh = navigator.language.startsWith("zh");
function render() {
  document.documentElement.lang = zh ? "zh-CN" : "en";
  texts.forEach((el,i) => el.textContent = zh ? el.dataset.zh : english[i]);
  document.querySelector("#lang").textContent = zh ? "EN" : "中文";
  const suffix = view === "replay" ? "replay-labeled" + (zh ? "-zh" : "") : view;
  screenImage.src = "images/" + suffix + ".png";
  screenImage.alt = "Kinet · " + view;
  document.querySelector("#full").href = screenImage.getAttribute("src");
  document.querySelectorAll("[data-view]").forEach(el => {
    el.setAttribute("aria-pressed", String(el.dataset.view === view));
  });
}
document.querySelector("#lang").onclick = () => { zh = !zh; render(); };
document.querySelectorAll("[data-view]").forEach(el => {
  el.onclick = () => { view = el.dataset.view; render(); };
});
render();
