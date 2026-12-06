// Applies the saved theme before first paint.
try {
  const saved = localStorage.getItem("maskdock.theme");
  if (saved === "light" || saved === "dark") document.documentElement.setAttribute("data-theme", saved);
} catch {
  document.documentElement.removeAttribute("data-theme");
}
