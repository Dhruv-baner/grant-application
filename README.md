# Margin

Turns a client enquiry into a first draft of a **BSFZ application** for the German R&D tax credit (the *Forschungszulage*), and estimates the credit. A consultant reviews it and signs it off. Built for Ignite Group's technical challenge, Track B.

---

## 1. How to run it

You need **Python 3.11+** and **Node 20+**.

```bash
git clone <this repo> && cd grant-application
make setup     # installs everything and creates your .env
make dev       # backend on :8000, frontend on :3000
```

Then open **http://localhost:3000** and press **Start the demo**.

- No `make`? On Mac or Linux:
  ```bash
  python3 -m venv .venv && .venv/bin/pip install -r backend/requirements.txt
  (cd frontend && npm install) && cp .env.example .env
  (cd backend && ../.venv/bin/python -m uvicorn app.main:app --port 8000) &
  (cd frontend && npm run dev)
  ```
  On Windows (PowerShell), run the last two lines in two separate windows:
  ```powershell
  python -m venv .venv
  .venv\Scripts\pip install -r backend\requirements.txt
  cd frontend; npm install; cd ..; copy .env.example .env
  cd backend; ..\.venv\Scripts\python -m uvicorn app.main:app --port 8000
  cd frontend; npm run dev
  ```
- **It works without an API key:** the cost figures, the R&D check, the draft and the Word and PDF files. Only the AI parts are disabled.
- **To switch the AI on,** put your key in `.env` and restart the backend. The top right then says "AI enabled".
  ```bash
  ANTHROPIC_API_KEY=your-key-here
  ```
- **Check it:** `make test` runs the tests, and `make evals` measures the R&D check on 128 labelled cases.

**A two-minute tour**
1. **Start the demo** opens the brief's sample (Musterfeld Sensorik). Create the draft. It stays unsaved until you press **Save**.
2. Read the credit at the top, and the notes in the margin beside the passages they refer to.
3. **Check with AI**, then download the Word or PDF file.
4. Go back, pick the **website redesign** sample, and see it stopped as routine work.

```
backend/    FastAPI app: rules, cost engine, draft, AI, files, tests
frontend/   Next.js screens
```

---

## 2. The main decisions

```mermaid
flowchart LR
    A["1. Intake<br/>typed, sample or document"] --> B["2. Cost engine<br/>plain code"]
    A --> C["3. R&D rules<br/>word list"]
    B --> D["4. Draft<br/>client's own words"]
    C --> D
    D --> E["5. AI second opinion<br/>optional"]
    E --> F["6. Consultant review<br/>edit, check, sign off"]
    F --> G["7. Word or PDF"]
```

- **Rules first, AI second, a person last.** A tax filing is the consultant's responsibility, so the tool advises and a person decides.
- **The money is plain code.** Exact decimals, tested against the brief's sample, and the AI never sees the costs.
  ```python
  eligible = personnel + 0.70 * contractors + depreciation   # each year, capped at 12m
  credit   = eligible * (0.35 if is_sme else 0.25)           # SME: under 250 staff, revenue up to 50m
  # the brief's sample: 335,000 eligible -> 117,250 credit
  ```
- **The R&D check is a visible word list,** not a black box. Every answer points to the sentence that caused it, and the list is a config file anyone can edit.
  ```yaml
  - id: un_plain
    criterion: uncertainty        # one of: new knowledge, uncertainty, systematic approach, routine
    weight: 2
    phrases: ["we do not know", "we are not sure", "unclear whether"]
  ```
- **The draft uses only the client's own words.** Anything missing becomes **[Consultant to confirm]**. A visible gap is safer than an invented sentence.
- **AI answers are checked, not trusted.** Every quote must appear word for word in the client's text. Made-up numbers and names are refused.
  ```
  rules and AI agree               -> confirmed
  they differ, AI quotes check out -> the AI's answer, both shown
  AI off, failed, or a quote fails -> the rules stand
  ```
- **Nothing is lost.** Every edit is a new version, with an audit trail. A saved enquiry can't be deleted.
- **Measured, not claimed.** The test cases were written and frozen before the rules were tuned.
  - Rules: **30 of 40 right (75%)**, with no costly mistakes.
  - AI: measured by a button on the **Evals** page.
  - An earlier, harder set scored lower for the rules (40%). Those cases are kept in the list.

**The stack, step by step**

| Step | Tool | Why |
|---|---|---|
| Screens | Next.js, React, Tailwind | Fast to build, and Vercel hosts it natively |
| Intake and checks | Python, FastAPI, Pydantic | Input is checked on the server, not just on screen |
| Credit | Python with exact decimals | Floats give 117,249.99999999999 |
| R&D check | Word list in a YAML file | Explainable, repeatable, free |
| AI | Claude through Anthropic's API | One setting per job, so models can be swapped |
| Storage | SQLite on a laptop, Postgres (Neon) when hosted | Same code on both, tested on both |
| Files | python-docx, ReportLab | Install with plain `pip`, no extra programs |
| Tests | pytest, vitest, GitHub Actions | Every change runs the backend, the frontend and Postgres |
| Hosting | Vercel (two projects) | Free, and the frontend and backend deploy separately |

---

## 3. What I'd do next

```mermaid
flowchart LR
    subgraph NOW["First: make it safe to share"]
        direction TB
        A1["Login and roles"]
        A2["Backups and safe database changes"]
        A3["Agreement with the AI provider"]
    end
    subgraph NEXT["Then: prove it works"]
        direction TB
        B1["Real cases written and labelled by consultants"]
        B2["German terms checked by a native speaker"]
        B3["Wording checked by a BSFZ expert"]
    end
    subgraph LATER["Later: make it do more"]
        direction TB
        C1["Read scanned documents"]
        C2["Enquiries arrive from email or a CRM"]
        C3["The full rules: older years, full SME test, 20% overheads"]
        C4["Watch errors, AI cost and useful marks"]
    end
    NOW --> NEXT --> LATER
```

**The order:** safety first, because anyone with the link can see every enquiry today. Then proof, because the labels were written by me and not by a consultant. Then more features.

**Known limits:** the R&D check reads words, not meaning, so routine work described with the right words can still look like R&D. The AI is the second opinion for that, and a person always decides.
