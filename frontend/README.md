# Pulso frontend

I use Next.js 16, React 19, and strict TypeScript. I keep pages and components in `app/`, styles in `app/styles.css`, public images in `public/`, and tests in `tests/`.

I show ingredients, purchases, products, recipes, expenses, sales, financial analysis, files, and chat. I include confirmation cards, image and audio uploads, progressive answers, business settings, and light or dark mode. I keep product images small enough to show the financial details.

## Run locally

I use Node.js 22 and npm. I start the backend first using its [README](../backend/README.md). From `frontend/`, I run:

```bash
npm ci
npm run dev
```

I open [Pulso](http://localhost:3000). My API proxy uses `http://127.0.0.1:8000` by default. I set `BACKEND_URL` before starting or building if the backend is elsewhere. I never put a Gemini key in the browser.

For a production build, I run:

```bash
npm run build
npm run start
```

For the complete Docker setup, I follow the [Project README](../README.md).

## Checks and limits

```bash
npm run typecheck
npm test
```

I use Node's test runner, not Vitest or Playwright. My frontend shows backend data and confirmation previews; the backend checks permissions and saves changes. I display the configured model and business instructions without exposing the effective system prompt. I show recorded AI use without inventing provider quotas or costs.
