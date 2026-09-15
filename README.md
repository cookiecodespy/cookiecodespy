# Tomás Sotz

**I run the technical side of a software company — and build the AI systems it runs on.**

Technical direction at **BlueBox** · Ingeniería Civil Informática @ Universidad San Sebastián · Santiago, Chile 🇨🇱
Bilingual EN/ES — part of my childhood in the United States · Going deeper into **AI and security**

[Portfolio](https://cookiecodespy.github.io) · [LinkedIn](https://www.linkedin.com/in/tomas-sotz-a38a11340/) · [Email](mailto:tomas.sotz@blue-box.cl)

---

## Selected work

**[AgentOS — case study](https://github.com/cookiecodespy/agentos-case-study)** · multi-agent orchestration
A kernel that turns one terminal into a team: you describe a project, a chief plans it, managers and workers execute it, and you never carry messages between models by hand. v1 passed acceptance on the **sixth clean attempt**, with **14/14 checks verified against the running machine** — including a worker killed mid-task, deterministically, detected in 2 seconds and retried exactly once.
*Architecture, acceptance evidence, limitations and postmortems are public. The implementation is not.*

**[DONNA — case study](https://github.com/cookiecodespy/donna-case-study)** · local AI, containment, audit
A personal assistant running on local models with a workspace boundary that fails closed. The writeup is built around a finding in my own code: a "zero external connections" guarantee that had **never once worked**, while the self-test reported success — and the timestamps that proved it.

**[spanish-news-nlp-pipeline](https://github.com/cookiecodespy/spanish-news-nlp-pipeline)** · Python
Fully reproducible Spanish-language NLP pipeline: RSS collection → weak supervision → leakage-safe splits → baselines → honest macro metrics. Runs end to end on a laptop in under a minute. CI, tests, MIT.
Now evolving in public into a research pipeline for agent engineering, on a default-deny source allowlist where **external content is data, never instructions**.

**[LifeOS](https://github.com/cookiecodespy/habit-app)** · JavaScript / PWA
Offline-first daily planner and habit tracker with natural-language task capture in Spanish. No backend. The JSX is **precompiled offline** into a self-contained bundle, so the app ships under a CSP with no `unsafe-eval`, and boots are verified headless instead of by hand.

---

## How I work

Most of what I build runs unattended. In that world the interesting engineering isn't the model — it's what happens when the system is wrong and nobody is watching.

So I keep receipts, and I write down what I could *not* prove:

- My project state documents label every claim **`[VERIFIED]` / `[ASSERTED]` / `[UNKNOWN]`**. An agent reporting "done" is not evidence of anything.
- My orchestration kernel ships a **19 KB limitations document** — what it does *not* do, sitting next to what it does, including the debts that are still open.
- When my own diagnosis of a compositor crash turned out to be wrong, the postmortem says so in writing: *"the previous diagnosis was false."*
- I found that the "100 % offline" guarantee in one of my own projects had **never once worked** — an import error swallowed by `2>/dev/null || true`. The timestamps are in the writeup: a real `git fetch` at 16:21:45, and the self-test at 16:21:51 reporting *"external connections: 0."*

That last one became the rule I care about most: **failing closed isn't enough — it has to fail loudly.** A guard that aborts silently is a guard you don't have.

---

## Stack

`Python` `TypeScript` `JavaScript` `Bash` · `Next.js` `Node` `React` · `PostgreSQL` `SQLite`
`Linux (Arch/Hyprland)` `Docker` `GitHub Actions` · local LLMs via `Ollama` · multi-agent harnesses and custom control layers

---

## Background

**Ingeniería Civil Informática** — Universidad San Sebastián, Santiago
Technical direction, product and operations at **BlueBox**, a software company working in business systems, logistics/WMS, automation and applied AI.
Long-term focus: **artificial intelligence and cybersecurity.**

[<img src="images/it-essentials.png" alt="Cisco IT Essentials verified badge" width="80">](https://www.credly.com/badges/a2f54417-2ce5-4580-9d05-7e8fa212b17f/public_url)

**Cisco IT Essentials** — Cisco Networking Academy · [verified on Credly](https://www.credly.com/badges/a2f54417-2ce5-4580-9d05-7e8fa212b17f/public_url)

---

Open to serious technical conversations about agent systems, applied AI, infrastructure and security. Reach me in **English or Spanish**.
