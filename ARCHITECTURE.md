@'
# Twiggy Genie — Architecture

## Overview
Twiggy Genie is an AI-powered food ordering system built with a FastAPI commerce backend, remote MCP server, and conversational Genie agent.

## Components

### 1. Commerce API
- User signup and login.
- Restaurant and menu discovery.
- Cart and order management.
- Dietary and allergen validation.
- Order preview, confirmation, tracking and cancellation.

### 2. Genie Agent
- Natural-language intent understanding.
- Deterministic intent routing.
- LLM-powered conversational handling.
- MCP tool execution with bounded rounds and tool calls.
- Multi-turn cart editing and order confirmation.

### 3. MCP Server
Exposes authenticated tools for restaurant search, menu retrieval, cart operations, delivery location updates, order preview, tracking and cancellation.

## Architecture Flow

User → React Frontend → FastAPI → Genie Agent → MCP Client → MCP Server → Shared Services → PostgreSQL

REST APIs and MCP tools use shared backend services to enforce business rules consistently.

## Database
PostgreSQL stores users, dietary profiles, restaurants, dishes, carts, cart items, orders, order items, confirmations and pending actions.

## Safety
- Backend-enforced dietary and allergen checks.
- Closed restaurants cannot accept orders.
- One restaurant per cart.
- Cart replacement requires explicit confirmation.
- Orders require preview and explicit confirmation.
- Orders above ₹2,000 require additional acknowledgement.
- Direct LLM order placement is disabled.
- User-owned resources are protected by JWT authentication.
- Restaurant and dish content is treated as untrusted data.

## Order Lifecycle
PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED

Eligible early-stage orders can be cancelled.

## Technology Stack
Python, FastAPI, PostgreSQL, SQLAlchemy, MCP Python SDK, JWT, Gemini/Groq, React and Vite.
'@ | Set-Content ARCHITECTURE.md