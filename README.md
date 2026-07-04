# WhatsApp-Integrated Field Assistant

A portfolio project demonstrating LLM engineering for humanitarian field operations: a WhatsApp Business Cloud API webhook that answers program staff questions using Anthropic Claude, a grounded humanitarian knowledge base, short conversation memory, explicit failure handling, and a lightweight evaluation loop.

The use case is a beneficiary support and program knowledge assistant for field staff working on a fictional East Africa cash assistance program. Staff can ask practical WhatsApp questions like:

- How do I register a new beneficiary who lost their ID documents?
- What is the eligibility criteria for the cash transfer program?
- A beneficiary says they have not received payment. What are the steps?
- Translate this message to Swahili: Please bring any ID document you have.

The project is synthetic, but the engineering choices are meant to look like real deployment work: small-screen responses, low-connectivity assumptions, non-technical users, privacy-aware memory, and strict uncertainty behavior.

## Why This Matters in a Humanitarian Context

Humanitarian field teams often work under pressure with uneven connectivity, high staff turnover, and locally specific program rules. A useful AI assistant in this setting must be more than a chatbot. It needs to:

- Answer from program guidance, not internet guesses.
- Avoid making eligibility, payment, medical, legal, or safeguarding decisions.
- Be clear for field staff who may be moving between households or working on basic phones.
- Fail safely when the model, network, or message format is unsupported.
- Produce logs and evaluations that program and technical teams can review.

## Architecture

```text
                 WhatsApp user / field staff
                            |
                            v
                  WhatsApp Business Cloud API
                            |
                            v
                    Meta webhook callback
                            |
                            v
             +-------------------------------+
             | FastAPI app: main.py          |
             | - verifies webhook            |
             | - logs inbound/outbound       |
             | - routes text/media/status    |
             +---------------+---------------+
                             |
         +-------------------+-------------------+
         |                                       |
         v                                       v
+-------------------+                 +-------------------+
| whatsapp/parser.py|                 | memory/store.py   |
| normalize payload |                 | SQLite last turns |
+-------------------+                 +-------------------+
         |                                       |
         +-------------------+-------------------+
                             |
                             v
                    +----------------+
                    | llm/prompts.py |
                    | system prompt  |
                    | KB grounding   |
                    +-------+--------+
                            |
                            v
                    +----------------+
                    | llm/client.py  |
                    | Anthropic API  |
                    +-------+--------+
                            |
                            v
                    +--------------------+
                    | whatsapp/client.py |
                    | send text response |
                    +--------------------+
```

## Project Structure

```text
whatsapp-field-assistant/
├── README.md
├── main.py
├── llm/
│   ├── client.py
│   ├── prompts.py
│   └── evaluator.py
├── whatsapp/
│   ├── client.py
│   └── parser.py
├── memory/
│   └── store.py
├── knowledge/
│   └── program_kb.md
├── tests/
│   ├── test_prompts.py
│   └── test_parser.py
├── eval/
│   └── golden_set.json
├── .env.example
├── requirements.txt
└── deploy.md
```

## Prompt Engineering Design

The most important file is `llm/prompts.py`. It builds a multi-layer system prompt with explicit comments explaining why each layer exists.

The prompt includes:

- Role definition: the assistant supports humanitarian field staff on a specific fictional cash assistance program.
- Behavioral constraints: it must not make eligibility decisions, promise payments, invent policy, give medical advice, give legal advice, or collect sensitive personal data.
- Uncertainty handling: if guidance does not support an answer, it says it does not have the information and refers the user to the Program Officer Hotline.
- Tone calibration: short, plain, practical language for field staff in East Africa.
- Unsupported content fallback: voice notes, images, documents, videos, and long messages are handled explicitly.
- Language handling: if the user writes in Swahili, the assistant should answer in simple Swahili.
- Knowledge grounding: the model uses `knowledge/program_kb.md` as the source of truth.

The prompt separates program knowledge from behavior rules. That is deliberate: program teams should be able to revise SOP content without weakening safety constraints.

## Memory and Context Design

`memory/store.py` stores the last 5 exchanges per phone number in SQLite. The assistant uses this context for follow-up questions and repeated-message detection.

Design tradeoff:

- Benefit: short memory makes WhatsApp follow-ups more natural.
- Risk: humanitarian conversations may contain sensitive personal data.
- Decision: keep only recent turns, prune old records, and make the system useful even if memory is wiped.

This is stateless-friendly. If a Render/Railway container restarts and local SQLite state disappears, the assistant can still answer from the system prompt and knowledge base. Memory improves continuity; it is not required for core operation.

Users can reset their session by sending:

```text
new
```

or:

```text
restart
```

## Failure Mode Inventory

| Failure mode | Handling |
| --- | --- |
| Voice note | Responds: type the question because voice transcription is not enabled. |
| Image | Acknowledges image and asks for a short text description. |
| Document | Asks user to summarize the question without personal details. |
| WhatsApp delivery status | Logs status callback and does not send a model response. |
| Empty text | Asks user to type a short program question. |
| LLM timeout or API error | Logs the error and sends a graceful fallback with Program Officer contact. |
| Out-of-scope medical question | Refuses medical advice and refers to qualified health provider/local clinic. |
| Out-of-scope legal question | Refuses legal advice and refers to Program Officer/legal aid pathway. |
| Unknown program policy | Says it does not have the information and provides the Program Officer Hotline. |
| Repeated identical message | Detects repeat and asks the LLM to vary wording without changing policy. |
| Very long message | Truncates before the LLM and asks for a shorter version if key details are missing. |

## Evaluation Approach

The project includes a basic golden-set regression evaluation:

- `eval/golden_set.json` contains 15 cases.
- Cases cover on-scope questions, missing documents, ambiguous eligibility, payment issues, medical/legal out-of-scope questions, Swahili, translation, safeguarding, and uncertainty.
- `llm/evaluator.py` sends each question to Claude and checks expected and forbidden keywords.

Run:

```bash
python -m llm.evaluator
```

Run a smaller smoke test:

```bash
python -m llm.evaluator --limit 3
```

What "good" looks like at pilot scale:

- High pass rate on golden-set regression cases.
- Low hallucination rate in human review.
- Correct escalation behavior for medical, legal, safeguarding, fraud, and unknown policy questions.
- Short responses that field staff can understand and act on.
- Measured response latency acceptable for WhatsApp use.
- Logs showing which failure modes are common, so product improvements are evidence-based.

With more time, I would add human rubric review, multilingual test sets, conversation-level evals, and production monitoring for unsafe claims or missing escalation language.

## Low-Connectivity Resilience

This project assumes connectivity will be imperfect:

- WhatsApp is the front end because field staff already use it.
- The webhook does not require rich UI assets.
- SQLite keeps lightweight local context without a separate database dependency.
- Memory loss does not break the assistant.
- Repeated-message detection handles users resending messages after network uncertainty.
- Responses are short enough for small screens and poor mobile data.
- Logs include timestamps for debugging delayed or duplicated webhook events.

## Local Development

Install dependencies:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Create environment variables:

```bash
cp .env.example .env
set -a
source .env
set +a
```

Run the server:

```bash
uvicorn main:app --reload --port "${PORT:-8000}"
```

In another terminal:

```bash
ngrok http 8000
```

Set the Meta webhook callback URL to:

```text
https://your-ngrok-domain.ngrok-free.app/webhook
```

Set the verify token in Meta to the same value as:

```text
WHATSAPP_VERIFY_TOKEN
```

## Deployment in Under 10 Minutes

Railway or Render can run this with:

```bash
uvicorn main:app --host 0.0.0.0 --port $PORT
```

Required environment variables:

- `ANTHROPIC_API_KEY`
- `ANTHROPIC_MODEL`
- `WHATSAPP_ACCESS_TOKEN`
- `WHATSAPP_PHONE_NUMBER_ID`
- `WHATSAPP_VERIFY_TOKEN`
- `SQLITE_DB_PATH`
- `LOG_LEVEL`
- `PORT`

Detailed Railway and Render steps are in `deploy.md`.

## Tests

Run:

```bash
python -m pytest tests -q
```

Current coverage focuses on:

- Prompt guardrail construction
- Prompt memory and repeated-message hints
- Long-message truncation
- WhatsApp text payload parsing
- WhatsApp status event parsing
- Media fallback messages
- Session reset command detection

## What I Would Add With More Time

- Voice transcription via Whisper or another speech-to-text model, with local-language review.
- Broader multilingual support beyond English and Swahili.
- Integration with ODK or KoboToolbox for approved beneficiary lookup.
- Human-in-the-loop escalation dashboard for uncertain or sensitive cases.
- Stronger webhook security using Meta request signature verification.
- Persistent managed database for longer pilots.
- Redaction of personally identifiable information before logging.
- Offline-first mobile workflow for field supervisors.
