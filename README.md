# Customer Support AI

A simplified, containerized intelligent customer support chatbot built with FastAPI, Streamlit, LangGraph, and Groq.

## Architecture

- **API Service (FastAPI)**: Handles the LangGraph logical flow, intent classification, and specialist routing.
- **Frontend Service (Streamlit)**: A modern, reactive Python-based UI for interacting with the support agent.

## Graph Flow Diagram

The customer support system uses a LangGraph state machine to route conversations through specialized agents. Here's the complete flow:

```
┌─────────────────────────────────────────────────────────────┐
│                    ENTRY POINT                              │
│              intent_classifier                              │
│              (classifies intent)                             │
└───────────────────────┬─────────────────────────────────────┘
                        │
                        │ (always)
                        ▼
            ┌───────────────────────┐
            │   state_evaluator     │
            │   (determines route)  │
            └───────────┬───────────┘
                        │
        ┌───────────────┼───────────────┐
        │               │               │
        │   (conditional routing)       │
        │                               │
        ▼                               ▼
┌───────────────┐              ┌───────────────┐
│    return     │              │cancel_reason  │
│               │              │               │
│ Entry:        │              │ Entry:        │
│ intent="return"│              │ intent="cancel"│
│ (line 178-179)│              │ AND           │
│               │              │ cancel_reason │
│               │              │ is None       │
│               │              │ (line 180-184)│
└───────┬───────┘              └───────┬───────┘
        │                               │
        │                               │ ⬅️ LOOPS BACK
        │                               │
        │                               ▼
        │                   ┌─────────────────its──────┐
        │                   │   state_evaluator     │
        │                   │   (re-evaluates)       │
        │                   └───────────┬───────────┘
        │                               │
        │                               │ (routes to retention/process/noop)
        │                               │
        └───────────────────────────────┼───────────────┐
                                        │               │
                                        ▼               ▼
                                ┌───────────────┐ ┌───────────────┐
                                │   retention   │ │    process    │
                                └───────┬───────┘ └───────┬───────┘
                                        │                 │
                                        └─────────┬───────┘
                                                  │
                                                  ▼
                                            [END]
```

### Entry Points

**`return` node:**
- **Source**: `state_evaluator` (conditional routing)
- **Condition**: `intent == "return"` (line 178-179)
- **Flow**: `intent_classifier` → `state_evaluator` → `return` → END

**`cancel_reason` node:**
- **Source**: `state_evaluator` (conditional routing)
- **Condition**: `intent == "cancel"` AND `cancel_reason is None` (line 180-184)
- **Flow**: `intent_classifier` → `state_evaluator` → `cancel_reason` → `state_evaluator` (loops back)

### All Node Entry Points from `state_evaluator`:

- **`conversation`**: When email not validated OR `intent_classifier_msg` is set
- **`tech`**: When `intent == "tech"`
- **`billing`**: When `intent == "billing"`
- **`return`**: When `intent == "return"`
- **`cancel_reason`**: When `intent == "cancel"` AND `cancel_reason is None`
- **`retention`**: When `intent == "cancel"` AND has `cancel_reason` AND eligible for retention
- **`process`**: When `intent == "cancel"` AND has `final_action` AND not processed
- **`noop`**: Default fallback when no action needed

### Flow Patterns

**Pattern 1: Simple agent response (most common)**
```
User Message → intent_classifier → state_evaluator → [agent] → END
                                                      (tech/billing/return/conversation)
```

**Pattern 2: Cancellation flow (multi-step within one turn)**
```
User Message → intent_classifier → state_evaluator → cancel_reason → state_evaluator 
                                                                    ↓
                                                          ┌─────────┴─────────┐
                                                          │                   │
                                                    retention            process/noop
                                                          │                   │
                                                          └─────────┬─────────┘
                                                                     ↓
                                                                    END
```

**Pattern 3: Next conversation turn**
```
[END reached] → Wait for next user message → intent_classifier (restart)
```

### Key Notes

- **END** means the conversation turn completes; the graph waits for the next user message, which restarts from `intent_classifier`
- Only `cancel_reason` loops back to `state_evaluator` for re-evaluation
- All other agent nodes (`tech`, `billing`, `return`, `conversation`, `retention`, `process`) go directly to END after processing

## Quick Start

### 1. Prerequisites
- Docker and Docker Compose
- Groq API Key

### 2. Configure Environment
Create a `.env` file in the root:
```bash
GROQ_API_KEY=your_key_here
```

### 3. Run with Docker Compose
```bash
docker-compose up --build
```

- **Frontend**: http://localhost:8501
- **API**: http://localhost:8000

## Features
- **Simplified Build**: Uses `pip` and `requirements.txt` for faster, standard builds.
- **No Virtual Environment Overhead**: Dependencies installed directly in lightweight containers.
- **Microservices Architecture**: Frontend and Backend are decoupled.
- **Intent-based Routing**: Handles technical, billing, returns, and cancellations.
- **Knowledge-aware**: Integrated with a local knowledge base.

## Project Structure
```
.
├── app/                  # FastAPI Backend
├── frontend/             # Streamlit Frontend
├── knowledge_base/       # Support data (CSV/Markdown)
├── Dockerfile            # API Dockerfile
├── docker-compose.yml    # Service Orchestration
└── requirements.txt      # API Dependencies
```

