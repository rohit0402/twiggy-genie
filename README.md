# Twiggy Genie 🍽️

**An AI-powered food ordering assistant with a FastAPI commerce backend, remote MCP server, and conversational web agent.**

Twiggy Genie helps users discover restaurants, explore menus, manage carts, and place orders using natural language while enforcing dietary restrictions, allergen safety, budget limits, and explicit order confirmation.

## Key Features

- Restaurant discovery with cuisine, price, rating, vegetarian and delivery-time filters.
- User authentication and personalized dietary profiles.
- Menu filtering based on dietary preferences and allergens.
- Cart management with multi-turn replacement confirmation.
- Order preview and explicit confirmation before placement.
- High-value order acknowledgement for totals above ₹2,000.
- Order tracking and cancellation.
- Remote MCP server exposing commerce tools.
- Conversational Genie agent with tool execution limits.
- Evaluation token endpoint for automated testing.
- Backend safety checks independent of LLM instructions.

## Architecture

The project has three main components:

1. **Commerce API:** FastAPI endpoints, authentication, database models and shared business services.
2. **MCP Server:** Exposes restaurant, menu, cart and order operations through Streamable HTTP.
3. **Genie Agent:** Understands user requests, calls MCP tools and supports multi-turn conversations.

See [ARCHITECTURE.md](ARCHITECTURE.md) for details.

## Technology Stack

- Python 3.11
- FastAPI
- PostgreSQL
- SQLAlchemy
- Pydantic
- Model Context Protocol (MCP)
- Gemini / Groq LLM providers
- JWT authentication
- React and Vite (frontend)

## Project Structure

```text
twiggy-genie/
├── backend/
│   ├── app/
│   │   ├── agent/
│   │   ├── api/
│   │   ├── core/
│   │   ├── db/
│   │   ├── mcp/
│   │   ├── models/
│   │   └── services/
│   ├── tests/
│   └── requirements.txt
├── frontend/
├── evaluation/
├── data/
├── ARCHITECTURE.md
└── README.md
```

## Local Setup

### Prerequisites

- Python 3.11+
- Node.js and npm
- PostgreSQL database
- Gemini or Groq API key

### Backend

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Create `backend/.env`:

```env
DATABASE_URL=your_postgresql_connection_string
JWT_SECRET_KEY=your_secret_key
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=1440

GEMINI_API_KEY=your_gemini_api_key
GROQ_API_KEY=your_groq_api_key

GEMINI_MODEL=your_gemini_model
GROQ_MODEL=your_groq_model
```

Never commit `.env` or expose API keys.

Initialize the database and seed the supplied restaurant and dish datasets using the project's database scripts.

Start the API:

```powershell
uvicorn app.main:app --reload
```

API documentation:

`http://127.0.0.1:8000/docs`

MCP endpoint:

`http://127.0.0.1:8000/mcp/`

The MCP endpoint requires an MCP-compatible client using the Streamable HTTP protocol; opening it directly in a browser is not a valid connection test.

### Frontend

```powershell
cd frontend
npm install
npm run dev
```

Use the frontend's configured API URL to connect to the running backend.

## Safety and Order Confirmation

- Dietary and allergen restrictions are checked by backend services.
- Closed restaurants cannot accept orders.
- A cart can contain dishes from only one restaurant.
- Replacing a cart requires explicit user confirmation.
- Every order requires a preview and explicit confirmation.
- Orders above ₹2,000 require an additional acknowledgement.
- Direct LLM-driven order placement is disabled.
- Order and cart operations are scoped to the authenticated user.
- Restaurant and dish content is treated as untrusted data.

## Evaluation

The evaluation directory contains sample intents and the evaluation runner.

The evaluation token endpoint is:

`POST /api/eval/token`

It creates a user with a dietary profile and returns a JWT for evaluation requests.

## License

Add the license applicable to this project before public distribution.