# Grant application assistant

A tool that turns a client enquiry into a first draft of a BSFZ application for the German R&D tax credit (Forschungszulage). FastAPI, Next.js, GitHub and Vercel. testing the website

> Disclosure: <!-- TODO: one line here if you have built a very similar challenge before, as the brief asks -->

## Run it

Needs Python 3.11+ and Node 20+.

```bash
make setup      # creates .venv, installs backend and frontend, copies .env.example to .env
make dev        # backend on :8000, frontend on :3000
make test       # backend tests
```

Without `make`:

```bash
python3 -m venv .venv && .venv/bin/pip install -r backend/requirements.txt
cd frontend && npm install && cd ..
cp .env.example .env
(cd backend && ../.venv/bin/python -m uvicorn app.main:app --port 8000) &
(cd frontend && npm run dev)
```

Then open http://localhost:3000. The top right shows whether the backend and the AI layer are up.

## A quick tour

1. **Queue** (home): click "Load sample enquiries" to add four invented companies.
2. **New enquiry**: click "Sample from the brief" to fill the form with Musterfeld Sensorik. The panel on the right shows the indicative credit (EUR 117,250) and the R&D check as you type. Click "Create draft".
3. **Review page**: the draft on the left, the checks and evidence on the right. Edit a section, tick the checks, then "Mark as reviewed".
4. **Download** the draft as Word or PDF from the review page. Tick "Include review notes" for an internal review copy.
5. Try "Website redesign (routine work)": the R&D check says unlikely, the form asks for a confirmation, and the draft carries a warning.

## AI is optional (and what it can and cannot do)

The tool works with no API key. Without one, the AI layer stays off and drafts come from a template.
To switch AI on, put your own key in `.env` as `ANTHROPIC_API_KEY`, then restart the backend. `.env` is git-ignored and the key is only read by the backend. It is never sent to the browser and never appears in a response.

With AI on, the review page offers three actions: **Check with AI** (a second opinion on the R&D question plus a sceptical reviewer's notes), **Rewrite with AI** and **Create German version**. The default model is `claude-sonnet-5-5`. Set `AI_MODEL` to change it for everything, or `AI_MODEL_JUDGE`, `AI_MODEL_CRITIC`, `AI_MODEL_WRITER` and `AI_MODEL_TRANSLATE` for one task.

### Limits of the guardrails

- The checks stop invented quotes, numbers of two or more digits, invented names, lost placeholders and lost labels. They cannot tell whether the AI's reading of the text is right, or whether German is good German.
- German headings and labels are my best German. A native speaker should check them before anything is sent.
- The two back-translation thresholds are guesses until they have been run on real translations.
- None of this has been run against the live API yet. All tests use a fake model. The first live run is the real test, and the backend log shows each rejection and its reason.

## Layout

```
backend/    FastAPI app: engine/ (cost rules), eligibility/ (R&D check), drafting/ (template draft), export/ (Word and PDF),
            storage/ (database), api/ (routes), schemes/ (scheme configs, later)
backend/    ... also evals/ (the labelled set and its measurements), research/ (the search agent), schemes/data/ (one YAML file per scheme)
frontend/   Next.js app (Tailwind): app/ (pages), components/, lib/ (API client, form logic), tests/
scripts/    environment check
```

## Decisions log

| Step | Decision | Why | Trade-off |
|---|---|---|---|
| 1 | One repo, `backend/` and `frontend/` | One link to clone, no drift between halves | Two processes to run |
| 1 | `pip` + `requirements.txt` | Works on any Python setup | No lockfile, slower installs |
| 1 | SQLite via SQLAlchemy | No server to install, Postgres later is a config change | Single-user, no concurrent writes at scale |
| 1 | API key optional, backend-only | Reviewers can run it with no accounts | AI features need your own key |
| 1 | `.gitignore` and `.env.example` before the first commit | A committed key stays in git history | None |
| 2 | Cost engine is a pure function with its rules in one file (`engine/rules.py`) | Easy to test, explain and change; no AI near the numbers | Rules are code, not editable by a consultant |
| 2 | `Decimal`, rounded half-up to cents per line; money sent as strings | A tax figure must be exact; floats can drift | Slightly more code than plain numbers |
| 2 | Cap applies per year, after the 70% contractor reduction | Matches the brief's definition of eligible costs | Real law has more detail, flagged to the consultant |
| 2 | Claim window is the current year plus 4 earlier years | Brief says "up to 4 years retroactive"; one setting to change | Reading of the brief, to confirm with Ignite |
| 2 | Impossible input is rejected; doubtful input is flagged | The consultant may know something the tool does not | Flags need judgement from a person |
| 3 | R&D check is rule-based triage with evidence, not a judge | Explainable, testable, free, works with no key | Cannot read meaning (see Known limits) |
| 3 | One shared result shape (`source` = rules or ai) | The AI judge later fills the same shape, so the UI and tests do not change | Result is a little more general than rules alone need |
| 3 | Signals live in `eligibility/signals.yaml`, English and German | A consultant can change what is looked for without code; clients write in German | Word lists need upkeep |
| 3 | Four verdicts plus a Germany gate; "unlikely" still allows drafting after a confirmation | Consultants know things the text does not; thin input gets "needs info", not a guess | One extra click for the consultant |
| 3 | Crude negation guard ("not", "no", "kein", "nicht"...) | Cheap fix for the most obvious false positive | Misses longer-range negation |
| 4 | Template draft first, built only from the client's own words and the cost engine's figures | Predictable, free, works with no key, and it is the fallback for the AI layer | Reads as structured, not polished |
| 4 | Missing facts become visible `[Consultant to confirm: ...]` placeholders, never guesses | A draft that says "confirm this" is safer than one that sounds convincing and is wrong | Consultant must fill them in |
| 4 | Draft is structured data (sections, ratings, notes), not one block of text | The UI, PDF and Word export all read the same object | More work than a text template |
| 4 | Drafts are append-only versions; edits and intake changes add a version, nothing is overwritten | A consultant never loses work, and history shows what changed | Storage grows |
| 4 | Numbers can never be edited in the draft; change the intake and the engine recalculates | One source of truth for money | Consultant cannot "just fix" a figure |
| 4 | The server enforces the "unlikely" confirmation (409 until confirmed) | A rule in the UI alone can be bypassed | Extra round trip |
| 4 | Status flow drafted, reviewed, sent. Editing after review reopens the draft. Sent is locked | A reviewed draft that later changes must be reviewed again | No un-send |
| 4 | Audit trail on every action; actor is a placeholder until there are logins | Shows who did what, which Ignite will need | Not a real identity yet |
| 4 | Ratings are rule-based and say so: they check for signals, not whether the case is convincing | Honest about what a template can judge | AI ratings arrive in the AI layer |
| 4 | Draft is in English; a note asks the consultant to check whether German is required | Matches the brief; German output is a later AI step | Not filing-ready if German is required |
| 4 | JSON columns for the intake and draft | The form will keep changing; drafts are always read whole | Cannot query inside them easily |
| 5 | Three screens: queue, intake form with a live panel, review page | One screen per job the consultant does | No dashboards or reporting yet |
| 5 | The review page is a document (serif text, rated sections) beside a rail of checks and evidence | The consultant reads the draft and the reasons side by side, and the uncertainty section stands out because that is what the BSFZ judges | Long page on a small screen |
| 5 | Every rating, status and verdict pairs a shape or word with its colour | Never colour alone | Slightly busier |
| 5 | Live panel calls the real cost and R&D endpoints (debounced), not a copy of the logic in the browser | One source of truth for the numbers | Needs the backend running |
| 5 | The browser only validates the obvious (blank, not a number, out of range). The server decides everything else | Rules cannot drift between two places | A second round trip for rare errors |
| 5 | Plain-language errors; unreachable backend says how to start it | Consultants are not developers | Some server messages are still technical |
| 5 | Tick-boxes for "before you send" are saved in the browser, not the database | Quick, no schema change | Not shared between people or machines. Move to the database before real use |
| 5 | Sample buttons on the new-enquiry form | A fast, repeatable demo | Remove or hide for real use |
| 5 | UI tested with real API responses saved as fixtures (`scripts/make_ui_fixtures.py`) | Tests use what the backend really returns | No browser tests yet (see below) |
| 6 | Word and PDF are built on the server from the saved draft, and download as plain links | The file, the screen and the numbers can never differ. No browser code to break | The server must be running to download |
| 6 | ReportLab for PDF instead of the HTML-to-PDF tool WeasyPrint | WeasyPrint needs system libraries that often fail to install on Windows and Mac; ReportLab installs with pip alone | Page layout is written in code, so it is plainer |
| 6 | python-docx for Word, with real Word styles | The consultant can keep editing the file in Word | Less design control than a PDF |
| 6 | Fonts (DejaVu, open licence) are bundled in `backend/app/export/fonts/` | German letters and the euro sign always print, on any machine | About 2.5 MB in the repo |
| 6 | Clean file by default; review notes are an opt-in "review copy" marked as internal on every page | Internal ratings and checks must not reach a client by accident | One more tick-box |
| 6 | A file for an unreviewed draft, or for an earlier version, is marked "DRAFT, not yet reviewed" on every page | Only a reviewed, current draft goes out unmarked | The mark goes away only by marking the enquiry as reviewed |
| 6 | Open `[Consultant to confirm: ...]` placeholders are highlighted in both formats | Nobody sends one by accident | None |
| 6 | Every export is written to the audit trail | Shows what left the building, in which format and version | A download is logged even if the file is never opened |
| 6 | File names are plain ASCII (`BSFZ-draft_Mueller-Soehne-GmbH_v2.pdf`) | Safe on every system, whatever the company is called | Umlauts are spelled out |
| 7 | Rules decide first. The AI then judges the same text from scratch (it is never shown the rules' answer) and one combiner turns the two into one final answer | One confirmed answer, and the AI cannot just agree with the rules | The AI's answer wins when it disagrees, so the guardrails below matter |
| 7 | Combiner: agree = confirmed. Disagree and every AI quote is verified = the AI's answer, with both verdicts shown. AI off, failed or unverifiable = the rules, marked "not yet checked by AI". Not registered in Germany = not eligible, always | Each case is small, testable and explainable | If the AI is confidently wrong with real quotes, it still wins |
| 7 | Every quote the AI gives must appear word for word in what the client wrote. Otherwise one retry, then the answer is discarded | The AI cannot invent evidence | A real quote can still be misread. The check proves the evidence exists, not that the reading is right |
| 7 | The AI rewrite and the German version are new versions, only on request. Nothing is overwritten | A consultant never loses work and always sees what changed | More versions in the history |
| 7 | The AI never sees costs or the credit, and its text is checked for invented numbers and names, lost placeholders and lost labels | Money stays with the cost engine | Numbers of one digit are not checked, and the name check can refuse a harmless word |
| 7 | German: headings, labels and the whole cost section are written in code. The AI translates only the client's own sentences, which are checked for numbers, tokens, language and length | The parts that must not be wrong cannot be wrong | The German headings need a native speaker's check |
| 7 | German: a second call translates back to English for the consultant. If the back-translation shares almost nothing with the original, the German is discarded | The only automatic way to notice a translation that drifted or obeyed text planted in the client's input | The two thresholds (0.20 and 0.40) are untuned guesses, and the scores are logged for tuning |
| 7 | Client text is sent inside tags and described as data, never as instructions. A closing tag typed by a client is defused | Basic defence against text that tries to give the AI orders | Not a guarantee. The checks above are the real protection |
| 7 | One model setting per task (`AI_MODEL`, `AI_MODEL_JUDGE` and so on), no automatic router | Easy to change and explain. Step 8 measures whether a cheaper model is good enough for a task | None |
| 7 | Tests can never reach the real API, even if `.env` holds a live key | A test run must not spend money or send client text anywhere | None |
| 8 | A labelled set of 28 enquiries, each with a one-line reason for its label, including the cases that fool the rules | A claim like "the AI is better" can be checked, and the weak spots are on purpose | The labels were written by the assistant, not a consultant, so the numbers are only as good as they are. A consultant should review them |
| 8 | The rules were not tuned on this set | Tuning on the test set would make every later number meaningless | The rules score 43%, and that is the honest baseline |
| 8 | Wrong answers are split into two costly kinds: routine work called R&D, and real R&D called routine | Exact-match accuracy hides which mistakes matter | Two extra numbers to read |
| 8 | The same rules and AI answers are combined three ways, and the table picks the combining rule | The rule is chosen from data | Only as good as the labels |
| 8 | Models are listed cheapest first and the cheapest one within 5 points of the best, and no worse on costly mistakes, is named | Routing is decided by a measurement, not by taste | Not run yet: it needs the key. `make evals-ai` does it |
| 8 | Faithfulness and awkward-input checks run on every case, for free | The draft cannot invent numbers, and strange input cannot crash a download | The checks are mechanical, so they do not judge quality |
| 9 | Schemes are YAML files with every fact tied to a source and the date it was checked. Unknown keys are refused | Adding a scheme is adding a file, and a figure can always be traced | The WBSO numbers were read on 2 December 2026 and will date |
| 9 | WBSO is shown as facts, a checklist and a side-by-side table. No Dutch credit is calculated | It is a payroll-tax reduction based on Dutch wages and hours, and the form has neither | The consultant must work the Dutch benefit out elsewhere |
| 9 | A finding is a paragraph that carries a citation from a search result. The passage and link come from the search API, not from the model. No citation, no finding | "Cited or dropped" is checked by code | A real source can still be misread, so every finding is accepted or rejected by a person |
| 9 | Research never changes a number or a verdict. It raises notes (for example a source saying 310 employees when the form says 85) | An unverified web page must not move a tax figure | The consultant has to act on the note |
| 9 | The agent is bounded: 5 searches, a token cap and a timeout. Web pages and the company name are described to the model as data | Cost and risk have a ceiling | A long search may be cut off, and the screen says so |
| 9 | A real run can be saved and replayed offline, always labelled as a replay. No example ships | A demo can survive a bad network without inventing results | Nothing to replay until you make one live run on a real company |
| Look | Plain words for status, one typeface, eight colours, five sizes, square corners, no boxes, shadows, italics or dashes. A test fails if any of that comes back | The tool should look like a calm office tool, not like generated design | Plainer than most dashboards |

## API

`POST /api/calculate` works out eligible costs and the indicative credit without storing anything. Example body: `backend/fixtures/sample_musterfeld.json` (the brief's sample: EUR 335,000 eligible, EUR 117,250 credit). Money is sent and returned as strings. Interactive docs at http://localhost:8000/docs.

`POST /api/eligibility` runs the R&D triage on the project text (`problem`, `uncertainty`, `novelty`, `approach`) plus `registered_in_germany`. It returns a verdict, the three BSFZ criteria each marked covered, weak or missing with the matching phrase and sentence, any routine-work signals, and a question for every gap. Example inputs are in `backend/fixtures/enquiries/`.

`POST /api/enquiries` saves an enquiry and builds the first draft (`confirm_low_eligibility` must be true if the R&D check says unlikely, otherwise the answer is 409 with the reasons). Also: `GET /api/enquiries` (the queue), `GET /api/enquiries/{id}`, `PUT /api/enquiries/{id}/draft` (consultant edit, new version), `PUT /api/enquiries/{id}/intake` (new intake, new template version), `PATCH /api/enquiries/{id}/status`, `GET /api/enquiries/{id}/versions`, `GET /api/enquiries/{id}/audit`.

`GET /api/enquiries/{id}/export?format=docx|pdf&version=N&review_notes=true|false` downloads the draft. Without `version` it exports the latest. Each export is added to the audit trail.

`POST /api/demo/seed` loads four sample enquiries (fictional companies) so the queue is not empty. Remove or protect this route before real use.

## Data

The database is a SQLite file at `backend/data/app.db`, created on first start and excluded from git. Tables: `enquiries`, `draft_versions` (append-only), `audit_events`.

## Evals

`make evals` measures the rules on 28 labelled enquiries (free, no key) and saves the report the **Evals** page shows. `make evals-ai` also measures the AI judge with `claude-haiku-5-5` and `claude-sonnet-5-5`, compares three ways of combining rules and AI, and names the cheapest model that is good enough. The first run of `make evals-ai` is yours: it needs your key and makes about 56 calls.

Baseline from the saved report: the rules get 12 of 28 exactly right (43%). They never call real R&D routine, but all three buzzword traps fool them and they miss the plain-words R&D. The labels were written by the assistant that built this tool and have not been reviewed by a consultant. Each has a one-line reason so you can disagree with it.

## Schemes and company research

Open an enquiry and choose **Schemes and research**. It shows which funding schemes might fit (the German credit, and the Dutch WBSO for a company with a Dutch presence), a side-by-side comparison with a source and a checked date on every figure, and a company research panel.

Research uses the Anthropic web search tool. Your account may need web search switched on by an organisation admin. If it is not, the screen shows the service's own message. The tool version is `web_search_20250305` and can be changed with `AI_SEARCH_TOOL` in `.env`. Findings are suggestions: you accept or reject each, and nothing changes a number. A live run can be saved as an example and replayed offline.

## The look

One typeface (IBM Plex Sans), eight colours, five sizes, spacing in steps of 4, 8, 16, 24, 40 and 64 pixels, corners square except 2 pixels on controls. Status is a plain word. There are no boxes, pills, shadows, gradients, italics, icons, em dashes, or middle dots. `frontend/tests/design.test.ts` and `backend/tests/test_design_rules.py` fail if any of that comes back.

## Known limits of the R&D check

The rule screen only sees words. Two fixtures document this on purpose:

- `buzzword_trap.json`: routine work written with R&D vocabulary scores as likely R&D.
- `plain_words_rd.json`: real research in plain words scores as "needs info".

Tests pin both results, so if the screen improves they will fail and tell us. The AI judge is built to beat this baseline, and the evals measure the difference.

## Tests

`make test` runs the backend tests (pytest) and the frontend tests (vitest). The frontend tests cover the form logic, the API client's error handling, and render every screen component with real API responses. There are no automated browser tests yet: a real browser run (clicking through the tour above) is still a manual check.

## Tests in GitHub

`.github/workflows/ci.yml` runs the backend tests and the frontend build on every upload. The Actions tab shows a green or red tick.

## What I would do next

Filled in as the build progresses.

## Licences

The bundled fonts are DejaVu, free to use and redistribute. See `backend/app/export/fonts/LICENSE-DejaVu.txt`.
