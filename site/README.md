# site/ (sources only)

Do not publish this folder. Cloudflare Pages must publish **`dist/site`**, the output of `python tools/build_site.py`: it adds the shared engine and UI modules, the merged `styles.css`, the stamped `sw.js` and the final `index.html`. See "Deploy the site to Cloudflare Pages" in the root `README.md`.
