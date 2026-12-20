# Smart Campus AI — Intelligent Campus Knowledge & Request Routing Platform

An AI-powered, local-first platform that combines intelligent request routing, knowledge-base question answering, resource monitoring, and document management into one unified campus assistant.

**Project Integration:** PS1 + PS7

---

## Project Overview

Smart Campus AI integrates two complementary problem-solving approaches:

- **PS1 — Low-Cost AI Request Router for Indian College Labs:** Intelligent request handling, local processing, caching, resource monitoring, and offline fallback.
- **PS7 — Local Database Question-Answering System:** Knowledge retrieval, AI-generated answers, document ingestion, and source-based responses.

The platform provides a unified interface for asking academic questions and managing campus knowledge while prioritizing local processing.

## Key Features

### AI Assistant
- Natural-language question answering.
- Local knowledge retrieval.
- AI-generated responses using a locally hosted model.
- Source references for retrieved information.
- Contextual chat interface.

### Intelligent Request Routing
- Local model request processing.
- Response caching.
- Offline fallback for unsupported questions.
- Request logging and route tracking.

### Analytics Dashboard
- Total request statistics.
- Local model request counts.
- Cache-hit statistics.
- Average response latency.
- Request activity and routing visualizations.

### System Monitoring
- CPU usage monitoring.
- Available RAM monitoring.
- Knowledge-base record statistics.
- Local model and cloud availability information.

### Knowledge Base
- Searchable knowledge records.
- Semantic retrieval and relevance scoring.
- Source-based answer generation.

### Document Management
- PDF document upload.
- Text extraction and knowledge ingestion.
- Document listing.
- Document deletion with associated knowledge cleanup.

## Technology Stack

| Component | Technology |
|---|---|
| Frontend | React, Vite, CSS |
| Backend | Python, FastAPI |
| Database | SQLite |
| AI Model | Ollama — Qwen 2.5 1.5B |
| Embedding Model | Nomic Embed Text |
| Data Visualization | Recharts |
| Icons | Lucide React |
| Version Control | Git and GitHub |

## System Architecture

```text
                 USER
                   |
                   v
          REACT FRONTEND
                   |
                   v
           FASTAPI BACKEND
                   |
          REQUEST PROCESSING
                   |
          INTELLIGENT ROUTER
                   |
       +-----------+-----------+
       |           |           |
       v           v           v
     CACHE     KNOWLEDGE    RESOURCE
                RETRIEVAL   MONITOR
                   |
                   v
             LOCAL OLLAMA
                   |
                   v
            ANSWER GENERATION
                   |
                   v
           SOURCE REFERENCES
                   |
                   v
             USER RESPONSE
```

## Project Structure

```text
Smart-Campus-AI/
|
|-- backend/
|   |-- main.py
|   |-- requirements.txt
|
|-- frontend/
|   |-- index.html
|   |-- package.json
|   |-- package-lock.json
|   |-- vite.config.js
|   |-- src.jsx
|   |-- style.css
|
|-- .gitignore
|-- README.md
```

## Installation and Setup

### Prerequisites

- Python 3.10 or later
- Node.js and npm
- Git
- Ollama for local AI generation

### 1. Clone the Repository

```bash
git clone https://github.com/Pranesh08-Tech/Smart-Campus-AI.git
cd Smart-Campus-AI
```

### 2. Set Up the Backend

Open a terminal:

```bash
cd backend
python -m venv venv
```

Activate the virtual environment on Windows:

```powershell
venv\Scripts\activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Start the backend:

```bash
python -m uvicorn main:app --reload
```

Backend API:

`http://127.0.0.1:8000`

API documentation:

`http://127.0.0.1:8000/docs`

### 3. Set Up the Local AI Model

Install Ollama and download the required models:

```bash
ollama pull qwen2.5:1.5b
ollama pull nomic-embed-text
```

Ensure Ollama is running before testing local AI functionality.

### 4. Set Up the Frontend

Open a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open the Vite URL shown in your terminal, normally:

`http://localhost:5173`

## API Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/v1/health` | Backend health |
| GET | `/api/v1/resource-status` | Resource monitoring |
| POST | `/api/v1/route` | Request routing |
| POST | `/api/v1/ask` | AI question answering |
| GET | `/api/v1/records` | Knowledge records |
| GET | `/api/v1/logs` | Request logs |
| GET | `/api/v1/analytics` | Analytics |
| POST | `/api/v1/documents/upload` | PDF upload |
| GET | `/api/v1/documents` | Document listing |
| DELETE | `/api/v1/documents/{document_id}` | Document deletion |

## Important Notes

- The platform is designed for local-first operation.
- Local AI generation depends on Ollama being available.
- Offline fallback can return retrieved knowledge when local generation is unavailable.
- The current cloud API configuration is disabled.
- PDF text extraction supports text-based PDFs; scanned documents may require OCR.
- Demonstration knowledge records are not verified institutional records.
- The project is a prototype and requires further security, performance, and institutional validation before real-world deployment.

## Future Enhancements

- Advanced vector-based retrieval.
- Authentication and role-based access.
- Multilingual campus assistance.
- Enhanced resource-aware routing.
- Persistent production database.
- Secure public deployment.
- Improved monitoring and benchmarking.

## Project Repository

**GitHub:** https://github.com/Pranesh08-Tech/Smart-Campus-AI

---

**Smart Campus AI — Making Campus Knowledge Smarter, More Accessible, and More Efficient.**
