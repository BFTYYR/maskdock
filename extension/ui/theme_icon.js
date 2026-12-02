// Shared SVG theme icon sync (pure createElementNS)

export function getEffectiveTheme() {
  const attr = document.documentElement.getAttribute("data-theme");
  if (attr === "light" || attr === "dark") return attr;
  const sysLight = typeof window.matchMedia === "function" &&
    window.matchMedia("(prefers-color-scheme: light)").matches;
  return sysLight ? "light" : "dark";
}

export function syncThemeIconButton(btn, lang = "en") {
  if (!btn) return "dark";
  const effective = getEffectiveTheme();
  const isDark = effective === "dark";
  const NS = ["http:", "//www.w3.org/2000/svg"].join("");

  while (btn.firstChild) btn.removeChild(btn.firstChild);

  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("width", "14");
  svg.setAttribute("height", "14");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("fill", "none");
  svg.setAttribute("stroke", "currentColor");
  svg.setAttribute("stroke-width", "2");
  svg.setAttribute("aria-hidden", "true");
  svg.dataset.icon = isDark ? "sun" : "moon";

  if (isDark) {
    // Sun icon -> click switches to light
    const circle = document.createElementNS(NS, "circle");
    circle.setAttribute("cx", "12");
    circle.setAttribute("cy", "12");
    circle.setAttribute("r", "4");
    svg.appendChild(circle);
    const rays = [
      ["12", "2", "12", "5"],
      ["12", "19", "12", "22"],
      ["4.93", "4.93", "7.05", "7.05"],
      ["16.95", "16.95", "19.07", "19.07"],
      ["2", "12", "5", "12"],
      ["19", "12", "22", "12"],
      ["4.93", "19.07", "7.05", "16.95"],
      ["16.95", "7.05", "19.07", "4.93"],
    ];
    for (const [x1, y1, x2, y2] of rays) {
      const line = document.createElementNS(NS, "line");
      line.setAttribute("x1", x1);
      line.setAttribute("y1", y1);
      line.setAttribute("x2", x2);
      line.setAttribute("y2", y2);
      svg.appendChild(line);
    }
    const label = lang === "tr" ? "Açık temaya geç" : "Switch to light theme";
    btn.setAttribute("aria-label", label);
    btn.setAttribute("title", label);
  } else {
    // Moon icon -> click switches to dark
    const path = document.createElementNS(NS, "path");
    path.setAttribute("d", "M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z");
    svg.appendChild(path);
    const label = lang === "tr" ? "Koyu temaya geç" : "Switch to dark theme";
    btn.setAttribute("aria-label", label);
    btn.setAttribute("title", label);
  }

  btn.appendChild(svg);
  return effective;
}
