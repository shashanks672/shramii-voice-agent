# Voice AI Agent · Repair visit confirmation

**Shashank S · Shramii AI/ML internship assignment**

Ten visits are booked for tomorrow. A simulated call checks whether someone will be home, records the problem and landmark, and decides whether to dispatch a technician, hold capacity or ask a person to intervene. All data is fictional. No phone number or paid API is required for the demo.

[**Watch or download the three-minute demo**](https://github.com/shashanks672/shramii-voice-agent/raw/refs/heads/main/docs/Shramii-Voice-AI-Demo.mp4) · [Video file](docs/Shramii-Voice-AI-Demo.mp4)

[Flow diagram](docs/Agent-flow.pdf) · [One-page integration design](docs/Integration-design.pdf) · [Eight case results](results/cases.json) · [Ten bilingual JSONL examples](data/training.jsonl) · [Verified test run](https://github.com/shashanks672/shramii-voice-agent/actions/runs/51977815816)

**Verified in GitHub Actions** · All 30 tests passed, including the PostgreSQL and MongoDB integration test. The [live database output](results/database.json) contains the eight-row dispatch list, the saved V08 document and all three review matches.

**Model check** · [Qwen 2.5 3B on a CPU runner](https://github.com/shashanks672/shramii-voice-agent/actions/runs/51978404321) extracted a washer issue from an English reply. The agent confirmed the visit, retrieved the inspection fee and escalated a separate Hindi hazard report. Inspect [the two logged calls](results/model.json).

### Demo chapters

| Time | What to look for |
| --- | --- |
| 0:00 | Calling menu, language handling and validated fields |
| 0:40 | FAQ pricing, customer reversal, a full slot and an urgent handoff |
| 1:20 | Eight test scenarios and compatible standby assignments |
| 1:40 | PostgreSQL schema, unique slot protection, query and results |
| 2:10 | MongoDB call document and human review query |
| 2:30 | Successful and failed traces, integration and verification |

## Try it

Download [Visit-Desk.html](results/Visit-Desk.html) and open the file locally to explore the recorded results without setup. For **new replies**, run the Python application. Python 3.12 is recommended. On macOS, `bash Run.command` installs the packages inside a project-specific virtual environment and presents four choices.

```bash
git clone https://github.com/shashanks672/shramii-voice-agent.git
cd shramii-voice-agent
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pytest -q
python -m agent web
```

Open [localhost on port 8765](http://127.0.0.1:8765). Use **Try a call** to hear the menu through browser speech synthesis, press a simulated key and type a reply. Each trial starts with V04's 11 am booking. The three 9 am slots are occupied. Schedule and Test cases show the fixed bilingual fixtures. A trial cannot change the batch schedule. Stop the server with Ctrl+C.

### Command-line examples

```bash
python -m agent call --key 1 --reply "Washer leaks, near City Park, 11 am. What is the inspection fee?"
python -m agent call --key 3 --reply "फ्रिज खराब है, मंदिर के पास, दोपहर 2 बजे।"
python -m agent call --key none
python -m agent call --key 7
python -m agent cases
python -m agent day
```

Results go into the ignored `runtime/` directory. The [saved day](results/day.json) and [document preview](results/documents.json) are reproducible examples. The program computes tomorrow in Asia/Kolkata on each run.

### Run a real model locally

Install [Ollama](https://ollama.com/), start it and make sure the local service is listening on port 11434. Download the model once if needed.

```bash
ollama pull qwen2.5:3b
python -m agent web --ollama
# Or use the model on all eligible calls in the daily batch
python -m agent day --ollama --db
```

The second command opens the simulator. Use `python -m scripts.verify_model` for the standalone live model check. Stop it before running the batch. The batch with `--db` requires the two services below. With `--ollama`, the LangChain chat adapter sends the prompt and a JSON schema to Qwen. The parser validates the model output. The web simulator applies the model to **Try a call** only. The reproducible fixtures use the local parser by default, which runs bilingual patterns through the same LangChain prompt and Pydantic output parser. This default makes no LLM or telephony request.

## How a call works

1. **Calling** checks prior suppression, plays the menu, records the raw response and handles wrong keys and missed calls. A straightforward cancellation skips extraction.
2. **Detail** asks for the appliance problem, landmark and time in one turn. English, Hindi and common mixed-language replies are supported. Slot values are local start hours 09, 11, 14 or 16. Uncertain times remain null. In model mode, literal checks prevent invented landmarks, unsupported slots and unsupported cancellations.
3. **Decision** checks hazards, contact preferences, conflicting replies, FAQ coverage and capacity. It gives one reason and one capacity action. Only a book action authorizes dispatch.
4. **Human** creates an open ticket with priority and phone permissions. The state is the handoff record. A worker or operator would consume these tickets in an integrated service.

[agent/graph.py](agent/graph.py) defines the LangGraph state and conditional edges. [agent/detail.py](agent/detail.py) contains the prompt, model adapter, validation, extraction and retrieval. [agent/plan.py](agent/plan.py) applies decisions to the roster.

**FAQ retrieval.** The [knowledge base](data/faq.json) has four bilingual entries about inspection, service hours, cancellation and payment. Phrase matching retrieves a single passage. With Ollama, a second LangChain prompt supplies that passage as context. A model response must match the verified quote or the agent uses the original passage. Local mode directly quotes the retrieved evidence. A ₹249 inspection fee is known. The total repair price is unknown, so the agent states that and routes to review. Ambiguous or missing matches take the same path.

## PostgreSQL and MongoDB

Use a dedicated mock database. Docker Compose binds both ports to loopback and uses development credentials. Start Docker Desktop or Docker Engine with Compose v2.

```bash
docker compose up -d --wait
RUN_DATABASE_TESTS=1 python -m pytest -q
python -m agent day --db
docker compose exec -T postgres psql -U repair -d repair < sql/tomorrow.sql
docker compose exec -T mongo mongosh --quiet repair < sql/handoffs.js
docker compose down
```

The integration test writes a mock batch. Running the CLI again adds a separate call history with new event IDs. The daily roster is replaced transactionally. The CLI saves the exact batch's schedule, sample MongoDB document and human matches in `runtime/database.json`. The standalone Mongo query shows recent events across runs. To use other disposable services, set `DATABASE_URL` and `MONGO_URL` with database names. Keep credentials out of Git.

| Store | Records | Reason |
| --- | --- | --- |
| PostgreSQL | Customers, technicians, visits, standby order, call responses, schedule and delivery outbox | Transactions, foreign keys, permanent suppression and unique capacity keys keep related state consistent. |
| MongoDB | Transcript turns, extracted JSON, FAQ evidence, decisions, review tickets and standby decisions | A single document can store different conversation shapes and be searched by review flag without joining turn tables. |

**Consistency.** [The schema](sql/schema.sql) uses a primary key on service day, technician and slot plus a unique constraint on day and visit. A hold occupies capacity but stays out of [the dispatch query](sql/tomorrow.sql). The batch locks the schedule for replacement in a single PostgreSQL transaction. This is a single-planner simulation with a dedicated database. Production writers would use booking versions as described in the design.

[Storage code](agent/storage.py) saves each event to a PostgreSQL outbox in the same transaction. MongoDB replaces or creates a document by event ID. Only acknowledged writes clear the outbox. If MongoDB is down, restore it and run `python -m agent sync`. A replay uses the same ID. Use [the Mongo query](sql/handoffs.js) to inspect V08 and find human cases.

**Optional embedded SQL check.** With Node.js and the Python environment active, run `npm install --no-save --no-package-lock @electric-sql/pglite` and then `node scripts/check-postgres.cjs`. The script executes the application schema, writes and query in embedded PostgreSQL and tries duplicate bookings. See [the saved SQL output](results/postgres.json).

## Results and assumptions

The [fixture](data/day.json) has ten initial reservations, three interchangeable technicians and four pre-consented standby customers. Each visit uses one fixed window. The planner handles explicit cancellations first, then processes other calls in fixture order. A move releases its previous slot only once a destination is available. Standby allocation takes the first compatible customer in queue order and uses released slots only. No original vacancy is offered to standby.

| Case | Customer event | Observed result | Capacity |
| --- | --- | --- | --- |
| 1 | Key 7 | Invalid key logged, corrective prompt | Hold for retry |
| 2 | No answer | Null key and no-answer event recorded | Hold for retry |
| 3 | Confirms, then says they will be away | New date needs review | Release |
| 4 | Maybe after lunch | Time stays null, human clarification | Hold |
| 5 | Requests 9 am when full | No overbooking, original time protected | Hold |
| 6 | Burning smell | Urgent review ticket | Hold |
| 7 | Asks for total repair cost | No invented price, human handoff | Hold |
| 8 | Do not call again | Suppress calls, non-phone review | Hold |

All eight isolated cases passed. The separate day fixture produced **eight dispatches** including three standby customers, three holds and one unused window. Case fixtures have their own scenario labels and cannot change consent or the roster for the day. The demo marks a retry as pending. A real telephony retry worker, future dates, routing by travel distance and a staffed operator interface are outside the simulation. The lexical fallback is conservative and does not cover every possible phrasing.

## Two trace examples

[Successful run tree](results/trace-success.json) · [Failed run tree](results/trace-failed.json)

The successful run confirms V02 after FAQ retrieval. The failed run deliberately injects malformed output through LangChain’s fake chat model. Pydantic rejects it before scheduling. A normal human escalation is a successful business outcome. The saved files are local run-tree exports. To generate hosted LangSmith share links for these two synthetic examples, use a personal key from [LangSmith](https://smith.langchain.com/).

```bash
python -m agent traces
python -m agent traces --share
```

The second command prompts for a hidden key or uses `LANGSMITH_API_KEY`. It verifies each remote run before sharing it. Anyone with the resulting links can view the two synthetic traces. Links are saved to `runtime/links.json`. No secret is included in this repository. Use only mock data.

## Review and testing

- [Flow tests](tests/test_flow.py) exercise the eight scenarios, bilingual replies, tool failures, grounded quotes and trace capture. Model transport and hosted tracing are stubbed in unit tests.
- [Storage tests](tests/test_storage.py) exercise replay and use real PostgreSQL and MongoDB when `RUN_DATABASE_TESTS=1`. The default test command skips this one integration test.
- [Training samples](data/training.jsonl) contain ten input/output pairs matching the schema. No model was fine-tuned.
- [Integration design](docs/Integration-design.pdf) describes proposed API routes, signed webhooks, consent, duplicate handling and failure recovery. Those production endpoints are design only.
- AI coding assistance was used to develop the implementation, tests and documentation.
