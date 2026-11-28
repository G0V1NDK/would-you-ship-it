# Product page

Static site, no build step, no external requests. Entry point: `index.html`, images in `assets/`.

Host it anywhere that serves static files:

- Local: `python3 -m http.server -d site 8000`, then open http://localhost:8000
- GitHub Pages: publish from the `/site` folder of `main`
- Any static host: upload the `site/` folder

Before publishing, fill the three empty `data-href` attributes in `index.html` (search for `TODO(manager)`): demo video, live demo and repository. A button stays hidden while its `data-href` is empty.
