# Product page

Static site, no build step, no external requests. Two pages: `index.html` (the overview) and `run.html` (how to run the project on your own computer). Images are in `assets/`.

Host it anywhere that serves static files:

- Local: `python3 -m http.server -d site 8000`, then open http://localhost:8000
- Any static host: upload the `site/` folder

## GitHub Pages

`.github/workflows/pages.yml` publishes `site/` on every push to `main`.

1. Push the repository to GitHub.
2. Open Settings, then Pages, and set Source to **GitHub Actions**.
3. The site appears at `https://<account>.github.io/<repo>/`.

The site is served under that `/<repo>/` sub-path, so every link and asset path in `index.html` and `run.html` is relative (`assets/...`, `run.html`, `index.html#how`) and none starts with `/`. Keep it that way when you edit.

