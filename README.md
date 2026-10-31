# SkyBook — Air Ticket Agent (AWS Strands)

A conversational flight-booking agent built with the [Strands Agents SDK](https://strandsagents.com) on Amazon Bedrock.
It can search flights, compare options, book tickets (with a confirmation step), look up a PNR, and cancel with refund rules.

```
air_ticket_agent/
├── airline_agent/
│   ├── agent.py        # Agent + system prompt + Bedrock model
│   ├── tools.py        # @tool functions the model can call
│   └── flight_data.py  # mock inventory & bookings (replace with a real API)
├── cli.py              # chat in the terminal
├── api.py              # FastAPI /chat endpoint for a web or mobile app
└── requirements.txt
```

## 1. Setup

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
aws configure            # credentials with bedrock:InvokeModel permission
```

In the AWS console → Bedrock → **Model access**, enable the Claude model you'll use.
Optional environment variables:

| Variable | Default |
|---|---|
| `BEDROCK_MODEL_ID` | `us.anthropic.claude-sonnet-4-6` |
| `AWS_REGION` | `us-west-2` |

(For Mumbai region use e.g. `AWS_REGION=ap-south-1` with an `apac.` inference-profile model ID that is enabled for your account.)

## 2. Run

**Terminal chat**
```bash
python cli.py
You: I need 2 economy tickets from Lucknow to Mumbai next Friday, non-stop
```

**HTTP API (for your app's frontend)**
```bash
uvicorn api:app --reload --port 8000
curl -X POST localhost:8000/chat -H "Content-Type: application/json" \
  -d '{"session_id":"u1","message":"Flights Delhi to Goa on 2026-10-15"}'
```

## 3. How it works

The agent loop is Strands: the model reads the tool docstrings, decides which tool to call, gets the result, and keeps going until it can answer.

| Tool | Purpose |
|---|---|
| `today` | resolves "tomorrow", "next Friday" |
| `list_airports` | city → IATA code |
| `search_flights` | filter by cabin, stops; sort by price/time/duration |
| `get_flight_details` | baggage, refundability, seats left |
| `book_flight` | refuses unless `user_confirmed=True` |
| `get_booking` | PNR lookup |
| `cancel_booking` | refuses unless confirmed; full refund if refundable, else 15% |

The confirmation flag is a guardrail in code, not only in the prompt, so the model can't book or cancel without first showing the user the total and asking.

## 4. Going to production

- **Real flights:** replace functions in `flight_data.py` with calls to a GDS/NDC provider (Amadeus Self-Service, Duffel, TBO, Travelport). Tool signatures can stay the same.
- **Payments:** add a `create_payment_link` tool (Razorpay/Stripe) and only issue the ticket after the payment webhook confirms.
- **Memory across restarts:** use a Strands session manager (`FileSessionManager` / `S3SessionManager`) instead of the in-memory dict in `api.py`.
- **Storage:** persist bookings in DynamoDB.
- **Deploy:** Amazon Bedrock AgentCore Runtime, Lambda, or ECS/Fargate behind API Gateway.
- **Safety:** add Bedrock Guardrails, auth on `/chat`, and never log full passenger PII.
