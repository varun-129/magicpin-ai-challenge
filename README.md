# magicpin AI Challenge: Vera Composer

## Approach

This implementation provides a robust, stateful conversation engine for "Vera," magicpin's outbound B2B messaging agent. The core architecture is built around a **4-Context Composer Model** (Category, Merchant, Trigger, Customer), ensuring that every generated message is heavily grounded in specific, localized realities rather than generic prose.

Key architectural decisions include:
- **Single-Prompt Design with Kind-Based Dispatch:** Instead of using complex multi-agent flows or chaining, the composer uses a single, dense prompt that dynamically injects framing rules and CTA policies based on the `trigger.kind` (e.g., `research_digest` vs. `recall_due`). This ensures strict adherence to the exact psychological levers required for each scenario.
- **Deterministic Generation:** The engine calls the Gemini API (`gemini-3.5-flash`) strictly at `temperature=0.0`. This maximizes reliability, ensures the model follows stringent negative constraints (no URLs, no taboo words), and prevents hallucinations of numbers or dates not explicitly provided in the context payload.
- **Defensive Post-Validation:** The composer enforces hard constraints post-generation. If an output contains a URL, a taboo word (derived from the category's voice profile), or an accidental qualifying question during an intent transition, the engine automatically catches it and re-prompts the LLM with a targeted `[SYSTEM ERROR]` to correct its mistake.
- **Stateful Conversational Safety:** Conversations are tracked in a custom `ConversationStore` that naturally defends against repetition and spam. The `conversation/handler.py` explicitly watches for auto-reply loops and hostile opt-outs to fail gracefully and autonomously end conversations.

## Tradeoffs Made

Given the constraints of the 24-hour challenge window, several deliberate simplifications were made to ensure stability and latency compliance:
- **Keyword-Based Classifiers:** Intent transitions (e.g., "let's do it") and hostile responses (e.g., "stop", "spam") are detected using lightweight keyword/heuristic matching rather than a dedicated LLM classification step or a fine-tuned NLP model. While this is fast and cheap, it may miss nuanced sarcasm or highly atypical phrasing.
- **In-Memory State Management:** `ContextStore` and `ConversationStore` are implemented as in-memory Python dictionaries. While they perfectly satisfy the atomic versioning and idempotency requirements for the test harness, a production environment would require a distributed data store like Redis or PostgreSQL to handle pod restarts and horizontal scaling.
- **No Retrieval/Embeddings (RAG):** For resolving digest items or patient content libraries, the engine relies on exact ID matching and direct context injection into the prompt context window. A more advanced approach would use semantic search/embeddings to fetch the most relevant content if the catalogs grow too large for the prompt window.

## What Additional Context Would Have Helped Most

While the provided synthetic dataset was exceptionally detailed, a few additions would have improved the Composer's zero-shot performance:
1. **Real Conversation History Examples:** The current context payloads provide structural turn data, but providing real transcripts of *successful* vs *failed* merchant interactions would have immensely helped tune the exact tone of Vera's follow-ups.
2. **Canonical Mapping of `trigger.kind` to Framing:** I manually derived 26 distinct CTA policies and conversational framings based on reverse-engineering the case studies. An explicit canonical rubric mapping every trigger type to its intended psychological lever (e.g., "always use reciprocity for CDE events") would have eliminated guesswork.
3. **Granular Customer Preference Data:** While `language_pref` and `preferred_slots` were present, more specific behavioral data (e.g., "prefers aggressive discounts" vs "prefers premium service") would have allowed for deeper personalization in the customer-scoped messages.

---

## How to Run

### Prerequisites

- Python 3.9+
- A valid **Gemini API key** from [Google AI Studio](https://aistudio.google.com/)

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Set your API key

```bash
export GEMINI_API_KEY="your-api-key"
```

### 3. Start the bot

```bash
python3 -m uvicorn bot:app --host 0.0.0.0 --port 8080
```

The server will be live at `http://localhost:8080`.

### 4. Verify it's running

```bash
curl http://localhost:8080/v1/healthz
# → {"status":"ok","uptime_seconds":1,"contexts_loaded":{...}}
```

### 5. Load the dataset and generate the submission

```bash
# Expand the seed dataset (run once)
python3 generate_dataset.py --seed-dir ./dataset --out ./dataset/expanded

# Generate all 30 submission messages
python3 scripts/generate_submission.py
# Writes dataset/expanded/submission.jsonl
```

### 6. Run the judge simulator (optional)

Edit the config block at the top of `judge_simulator.py`:
```python
LLM_API_KEY = "your_key_here"   # your Gemini key
```

Then run:
```bash
python3 judge_simulator.py
```

### Deploy to Render

1. Push this repo to GitHub
2. Go to [render.com](https://render.com) → **New > Blueprint**
3. Connect your repo — Render detects `render.yaml` automatically
4. Set `GEMINI_API_KEY` when prompted
5. Deploy. Your public URL will be `https://<app-name>.onrender.com`

Verify: `curl https://<app-name>.onrender.com/v1/healthz`
