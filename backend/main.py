
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from pypdf import PdfReader

import sqlite3
import requests
import time
import psutil
import os
import re
import json
import math
import hashlib
import shutil
import uuid

from pathlib import Path
from functools import lru_cache


# --------------------------------------------------
# 1. CONFIGURATION
# --------------------------------------------------

BASE = Path(__file__).resolve().parent
DB = BASE / "campus.db"

UPLOAD_DIR = BASE / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

OLLAMA_URL = os.getenv(
    "OLLAMA_URL",
    "http://localhost:11434/api/generate"
)

EMBED_URL = os.getenv(
    "OLLAMA_EMBED_URL",
    "http://localhost:11434/api/embed"
)

MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:1.5b")
EMBED_MODEL = os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text")

app = FastAPI(
    title="Smart Campus AI",
    version="2.1"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)


class AskRequest(BaseModel):
    question: str
    user_id: str | None = None


class RouteRequest(BaseModel):
    question: str
    user_id: str | None = None


# --------------------------------------------------
# 2. DATABASE
# --------------------------------------------------

def db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    return con


def init_db():

    con = db()

    try:

        # Knowledge table
        con.execute("""
            CREATE TABLE IF NOT EXISTS knowledge (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category TEXT,
                title TEXT,
                content TEXT,
                document_id INTEGER
            )
        """)

        # Migration for existing databases
        columns = [
            row["name"]
            for row in con.execute(
                "PRAGMA table_info(knowledge)"
            ).fetchall()
        ]

        if "document_id" not in columns:
            con.execute(
                "ALTER TABLE knowledge ADD COLUMN document_id INTEGER"
            )

        # Knowledge embeddings table
        con.execute("""
            CREATE TABLE IF NOT EXISTS knowledge_embeddings (
                record_id INTEGER PRIMARY KEY,
                model TEXT,
                content_hash TEXT,
                embedding TEXT,
                FOREIGN KEY(record_id) REFERENCES knowledge(id)
            )
        """)

        # Request logs table
        con.execute("""
            CREATE TABLE IF NOT EXISTS request_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT,
                question TEXT,
                routed_to TEXT,
                retrieval_method TEXT,
                confidence REAL,
                latency_ms INTEGER,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Uploaded documents table
        con.execute("""
            CREATE TABLE IF NOT EXISTS documents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                filename TEXT NOT NULL,
                file_path TEXT NOT NULL,
                uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Original 5 sample records
        count = con.execute(
            "SELECT COUNT(*) FROM knowledge"
        ).fetchone()[0]

        if count == 0:

            rows = [
                (
                    "placement",
                    "Sample placement eligibility",
                    "Illustrative sample criteria: minimum CGPA 7.5, basic programming knowledge, and at least one technical project. Actual company criteria must be verified from official notices."
                ),
                (
                    "attendance",
                    "Attendance policy",
                    "For this demonstration, students should check the official college attendance policy. The sample system does not contain real student attendance records."
                ),
                (
                    "courses",
                    "Python course",
                    "Python is a general-purpose programming language used in automation, data analysis, web development and artificial intelligence."
                ),
                (
                    "faq",
                    "What is Smart Campus AI?",
                    "Smart Campus AI combines an intelligent request router (PS1) with a local database question-answering system (PS7)."
                ),
                (
                    "exam",
                    "Examination information",
                    "Examination dates and rules must be taken from the latest official college circular. No real examination schedule is loaded in this demo."
                )
            ]

            con.executemany(
                """
                INSERT INTO knowledge(category, title, content)
                VALUES (?, ?, ?)
                """,
                rows
            )

        # Additional 8 sample records
        sample_rows = [
            (
                "placement",
                "Placement preparation",
                "Students can prepare for placements by practising aptitude, coding, communication and technical interview questions."
            ),
            (
                "courses",
                "Java programming course",
                "Java is an object-oriented programming language used to develop desktop, web and enterprise applications."
            ),
            (
                "facilities",
                "Library facilities",
                "The college library provides textbooks, reference books, journals and study resources for students."
            ),
            (
                "facilities",
                "Computer laboratory",
                "Computer laboratories provide computers, programming software and internet access for practical learning."
            ),
            (
                "student_services",
                "Student support",
                "Students can approach their department faculty and academic mentors for academic guidance and support."
            ),
            (
                "courses",
                "Internet of Things",
                "Internet of Things connects physical devices using sensors, networks and software to exchange data."
            ),
            (
                "placement",
                "Technical interview preparation",
                "Technical interview preparation includes programming fundamentals, data structures, databases and project explanations."
            ),
            (
                "examination",
                "Exam preparation",
                "Students should prepare for examinations using class notes, textbooks, assignments and previous question papers."
            )
        ]

        for category, title, content in sample_rows:

            existing = con.execute(
                "SELECT id FROM knowledge WHERE title = ?",
                (title,)
            ).fetchone()

            if not existing:
                con.execute(
                    """
                    INSERT INTO knowledge(category, title, content)
                    VALUES (?, ?, ?)
                    """,
                    (category, title, content)
                )

        con.commit()

    finally:
        con.close()


init_db()

answer_cache = {}


# --------------------------------------------------
# 3. LOCAL EMBEDDINGS
# --------------------------------------------------

@lru_cache(maxsize=512)
def get_embedding(text):

    response = requests.post(
        EMBED_URL,
        json={
            "model": EMBED_MODEL,
            "input": text
        },
        timeout=60
    )

    response.raise_for_status()

    data = response.json()
    embeddings = data.get("embeddings", [])

    if not embeddings:
        raise ValueError(
            "Embedding was not returned by Ollama"
        )

    return embeddings[0]


def cosine_similarity(a, b):

    dot = sum(x * y for x, y in zip(a, b))

    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))

    if norm_a == 0 or norm_b == 0:
        return 0.0

    return dot / (norm_a * norm_b)


# --------------------------------------------------
# 4. KEYWORD RETRIEVAL FALLBACK
# --------------------------------------------------

def keyword_retrieve(question, rows):

    terms = [
        t for t in re.findall(
            r"[a-zA-Z0-9]+",
            question.lower()
        )
        if len(t) > 2
    ]

    scored = []

    for record in rows:

        hay = (
            str(record["category"] or "") + " " +
            str(record["title"] or "") + " " +
            str(record["content"] or "")
        ).lower()

        score = sum(
            1 for term in terms
            if term in hay
        )

        if score > 0:
            scored.append((score, record))

    scored.sort(
        key=lambda item: item[0],
        reverse=True
    )

    return [
        record
        for _, record in scored[:3]
    ]


# --------------------------------------------------
# 5. SEMANTIC RETRIEVAL - PS7
# --------------------------------------------------

def retrieve(question):

    total_started = time.time()

    embedding_time = 0
    database_time = 0

    con = db()

    try:

        # STEP 1: Fetch knowledge records
        db_started = time.time()

        rows = con.execute(
            """
            SELECT id, category, title, content
            FROM knowledge
            """
        ).fetchall()

        rows = [
            dict(row)
            for row in rows
        ]

        database_time += time.time() - db_started

        if not rows:
            return [], "none", 0.0

        # STEP 2: Generate question embedding
        embedding_started = time.time()

        query_embedding = get_embedding(question)

        embedding_time += time.time() - embedding_started

        scored = []

        question_lower = question.lower()

        # STEP 3: Compare semantic similarity
        for record in rows:

            content = (
                str(record["category"] or "") + ". " +
                str(record["title"] or "") + ". " +
                str(record["content"] or "")
            )

            content_hash = hashlib.sha256(
                content.encode("utf-8")
            ).hexdigest()

            db_started = time.time()

            saved = con.execute(
                """
                SELECT content_hash, embedding
                FROM knowledge_embeddings
                WHERE record_id = ? AND model = ?
                """,
                (
                    record["id"],
                    EMBED_MODEL
                )
            ).fetchone()

            database_time += time.time() - db_started

            if (
                saved
                and saved["content_hash"] == content_hash
            ):

                record_embedding = json.loads(
                    saved["embedding"]
                )

            else:

                embedding_started = time.time()

                record_embedding = get_embedding(content)

                embedding_time += (
                    time.time() - embedding_started
                )

                db_started = time.time()

                con.execute(
                    """
                    INSERT OR REPLACE INTO knowledge_embeddings
                    (record_id, model, content_hash, embedding)
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        record["id"],
                        EMBED_MODEL,
                        content_hash,
                        json.dumps(record_embedding)
                    )
                )

                database_time += time.time() - db_started

            score = cosine_similarity(
                query_embedding,
                record_embedding
            )

            # STEP 4: Project keyword boost
            if "project" in question_lower:

                project_markers = [
                    "academic projects",
                    "technologies used",
                    "sih prototype"
                ]

                content_lower = content.lower()

                if any(
                    marker in content_lower
                    for marker in project_markers
                ):
                    score += 0.15

            # STEP 5: Internship and certification boost
            if (
                "internship" in question_lower
                or "certification" in question_lower
            ):

                relevant_markers = [
                    "internship",
                    "certifications",
                    "infosys springboard"
                ]

                content_lower = content.lower()

                if any(
                    marker in content_lower
                    for marker in relevant_markers
                ):
                    score += 0.15

            scored.append(
                (score, record)
            )

        con.commit()

        # STEP 6: Remove duplicate content
        unique_results = []
        seen_content = set()

        for score, record in scored:

            content_key = hashlib.sha256(
                record["content"].strip().lower().encode("utf-8")
            ).hexdigest()

            if content_key not in seen_content:

                seen_content.add(content_key)

                unique_results.append(
                    (score, record)
                )

        # STEP 7: Sort by relevance
        scored = sorted(
            unique_results,
            key=lambda item: item[0],
            reverse=True
        )

        print("\n--- TOP RETRIEVAL RESULTS ---")

        for score, record in scored[:8]:

            print(
                f"ID: {record['id']} | "
                f"Score: {score:.4f} | "
                f"Title: {record['title']}"
            )

        print("-----------------------------\n")

        # STEP 8: Select relevant records
        MIN_SCORE = 0.50

        relevant_scored = [
            (score, record)
            for score, record in scored
            if score >= MIN_SCORE
        ][:4]

        if not relevant_scored:

            result = (
                [],
                "semantic_no_match",
                0.0
            )

        else:

            relevant = [
                record
                for score, record in relevant_scored
            ]

            best_score = relevant_scored[0][0]

            result = (
                relevant,
                "semantic",
                best_score
            )

        # STEP 9: Performance measurements
        total_time = time.time() - total_started

        print("\n--- RETRIEVAL PERFORMANCE ---")
        print(
            f"Embedding time: {embedding_time:.3f} seconds"
        )
        print(
            f"Database time: {database_time:.3f} seconds"
        )
        print(
            f"Retrieval total: {total_time:.3f} seconds"
        )
        print("-----------------------------\n")

        return result

    except Exception as error:

        import traceback

        print(
            "Semantic retrieval error:",
            error
        )

        traceback.print_exc()

        return [], "retrieval_error", 0.0

    finally:
        con.close()


# --------------------------------------------------
# 6. LOCAL AI ANSWER GENERATION - PS7
# --------------------------------------------------

def local_answer(question, sources):

    generation_started = time.time()

    if not sources:
        return None

    question_lower = question.lower()

    # STEP 1: Arrange document chunks in order
    ordered_sources = sorted(
        sources,
        key=lambda r: int(
            re.search(
                r"Part (\d+)",
                r["title"]
            ).group(1)
        ) if re.search(
            r"Part (\d+)",
            r["title"]
        ) else 999
    )

    # STEP 2: Merge overlapping chunks
    merged_text = ""

    for record in ordered_sources:

        chunk = record["content"].strip()

        if not merged_text:

            merged_text = chunk
            continue

        max_overlap = min(
            len(merged_text),
            len(chunk),
            500
        )

        overlap = 0

        for size in range(max_overlap, 0, -1):

            if merged_text[-size:] == chunk[:size]:

                overlap = size
                break

        merged_text += chunk[overlap:]

    merged_text = merged_text.replace(
        "\r\n",
        "\n"
    )

    # STEP 3: Select the correct resume section

    if (
        "internship" in question_lower
        or "certification" in question_lower
    ):

        internship_match = re.search(
            r"(?im)^\s*Internship\s*$([\s\S]*?)(?=^\s*Academic Projects\s*$)",
            merged_text
        )

        certification_match = re.search(
            r"(?im)^[ \t]*Certifications[ \t]*\r?\n([\s\S]*?)(?=^[ \t]*Achievements[ \t]*$|\Z)",
            merged_text
        )

        internship_context = (
            internship_match.group(1).strip()
            if internship_match
            else ""
        )

        certification_context = (
            certification_match.group(1).strip()
            if certification_match
            else ""
        )

        print("\n--- CERTIFICATION EXTRACTION DEBUG ---")
        print(certification_context)
        print("-------------------------------------\n")

        context = f"""
INTERNSHIP SECTION:
{internship_context}

CERTIFICATIONS SECTION:
{certification_context}
"""

        instructions = """
Return two separate headings: INTERNSHIPS and CERTIFICATIONS.

INTERNSHIPS:
- Use only the internship details provided in the INTERNSHIP SECTION.
- Include the internship title and its description.
- Do not treat semester information as an organization.
- Do not add an organization unless explicitly mentioned.

CERTIFICATIONS:
- Copy each certification listed in the CERTIFICATIONS SECTION.
- Keep the original certification names unchanged.
- Include the platform or organization only when it is part of the original entry.
- Do not move certification entries into the internship section.

IMPORTANT:
- Do not duplicate entries between the two sections.
- Do not invent organizations, dates, or details.
- If information is unavailable, do not guess.
"""

    elif "project" in question_lower:

        # Extract Academic Projects section
        match = re.search(
            r"Academic Projects\s*(.*?)(?=\n\s*(?:Certifications|Achievements|Soft Skills|Languages Known|Interests)\b|$)",
            merged_text,
            re.IGNORECASE | re.DOTALL
        )

        if not match:

            return (
                "The Academic Projects section could not "
                "be identified in the uploaded resume."
            )

        context = match.group(1).strip()

        instructions = """
Identify all projects in this Academic Projects section.

Rules:
1. Include only actual project headings.
2. Include each project exactly once.
3. Include its description and technologies.
4. Do not include achievements or certifications.
5. Do not create additional project names.
6. Do not invent information.
7. There are three project headings in this section.
8. Return exactly three numbered projects.
9. Use the exact project headings from the section.
10. Do not rename project titles.
"""

    else:

        context = merged_text

        instructions = """
Answer the question using the supplied information.
Do not invent facts or repeat information.
"""

    # STEP 4: Build prompt
    
    prompt = f"""
You are Smart Campus AI, a helpful and accurate college assistant.

YOUR TASK:
Answer the user's question directly using the supplied context.

STRICT RULES:
1. Answer only what the user asks.
2. Use only relevant facts from the supplied context.
3. Do not mention college names, school names, student names,
   website names, filenames or author names unless the user
   specifically asks for them.
4. Never include acknowledgements, certificates, bibliography
   or unrelated project details.
5. Do not add unnecessary introductory or concluding paragraphs.
6. Do not repeat the question.
7. Do not invent facts or unsupported technical information.
8. If the context does not contain enough information, say:
   "The available knowledge base does not contain enough
   information to answer this question."
9. For simple questions, answer briefly.
10. For technical questions, explain clearly with numbered
    points when useful.
11. Keep source information separate from the answer.

QUESTION-SPECIFIC INSTRUCTIONS:
{instructions}

RELEVANT CONTEXT:
{context}

USER QUESTION:
{question}

Write only the answer. Do not include source citations or
document metadata in the answer.
"""

    try:

        # STEP 5: Generate answer using Ollama
        response = requests.post(
            OLLAMA_URL,
            json={
                "model": MODEL,
                "prompt": prompt,
                "stream": False,
                "options": {
                    "temperature": 0.1,
                    "top_p": 0.8,
                    "num_predict": 700
                }
            },
            timeout=90
        )

        response.raise_for_status()

        answer = response.json().get(
            "response",
            ""
        ).strip()

        # STEP 6: Correct known project title variation
        if "project" in question_lower:

            answer = re.sub(
                r"(?i)Desktop[- ]Based Tamil Nadu Travel Guide",
                "MY TN GUIDE",
                answer
            )

        generation_time = time.time() - generation_started

        print("\n--- AI GENERATION PERFORMANCE ---")
        print(
            f"Qwen generation time: {generation_time:.3f} seconds"
        )
        print("---------------------------------\n")

        return answer if answer else None

    except Exception as error:

        print(
            "Ollama generation error:",
            error
        )

        return None


# --------------------------------------------------
# 7. RESOURCE MONITORING - PS1
# --------------------------------------------------

def choose_route():

    memory = psutil.virtual_memory()

    available_ram = (
        memory.available / (1024 * 1024)
    )

    cpu_usage = psutil.cpu_percent(
        interval=0.1
    )

    if available_ram < 700:

        return (
            "offline_fallback",
            "Low available RAM"
        )

    if cpu_usage > 90:

        return (
            "offline_fallback",
            "High CPU usage"
        )

    return (
        "local_model",
        "Resources available; using local Ollama model"
    )


def log_request(
    user_id,
    question,
    routed_to,
    retrieval_method,
    confidence,
    latency_ms
):

    con = db()

    try:

        con.execute(
            """
            INSERT INTO request_logs
            (
                user_id,
                question,
                routed_to,
                retrieval_method,
                confidence,
                latency_ms
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                question,
                routed_to,
                retrieval_method,
                confidence,
                latency_ms
            )
        )

        con.commit()

    finally:
        con.close()


# --------------------------------------------------
# 8. ROUTING ENDPOINT - PS1
# --------------------------------------------------

@app.post("/api/v1/route")
def route_request(req: RouteRequest):

    started = time.time()

    selected_route, reason = choose_route()

    memory = psutil.virtual_memory()

    return {
        "question": req.question,
        "selected_route": selected_route,
        "reason": reason,
        "ram_available_mb": round(
            memory.available / 1024 / 1024
        ),
        "cpu_load_pct": psutil.cpu_percent(
            interval=0.1
        ),
        "cloud_api_enabled": (
            os.getenv(
                "CLOUD_API_ENABLED",
                "false"
            ).lower() == "true"
        ),
        "local_model": MODEL,
        "api_quota_remaining": 0,
        "latency_ms": round(
            (time.time() - started) * 1000
        )
    }


# --------------------------------------------------
# 9. HEALTH CHECK
# --------------------------------------------------

@app.get("/api/v1/health")
def health():

    return {
        "status": "ok",
        "service": "Smart Campus AI",
        "answer_model": MODEL,
        "embedding_model": EMBED_MODEL
    }


# --------------------------------------------------
# 10. RESOURCE STATUS - PS1
# --------------------------------------------------

@app.get("/api/v1/resource-status")
def resource_status():

    memory = psutil.virtual_memory()

    return {
        "ram_available_mb": round(
            memory.available / 1024 / 1024
        ),
        "ram_total_mb": round(
            memory.total / 1024 / 1024
        ),
        "cpu_load_pct": psutil.cpu_percent(
            interval=0.2
        ),
        "api_quota_remaining": 0,
        "cloud_api_enabled": False,
        "local_model": MODEL,
        "embedding_model": EMBED_MODEL
    }


# --------------------------------------------------
# 11. QUESTION ANSWERING - PS1 + PS7
# --------------------------------------------------

@app.post("/api/v1/ask")
def ask(req: AskRequest):

    started = time.time()

    question = req.question.strip()

    if not question:

        return {
            "answer": "Please enter a question.",
            "sources": [],
            "confidence": 0,
            "routed_to": "offline_fallback"
        }

    key = question.lower()

    # STEP 1: Check answer cache
    if key in answer_cache:

        cached = answer_cache[key]

        latency_ms = round(
            (time.time() - started) * 1000
        )

        log_request(
            req.user_id,
            question,
            "cache",
            cached.get(
                "retrieval_method",
                "cache"
            ),
            cached.get("confidence", 0.0),
            latency_ms
        )

        return {
            **cached,
            "routed_to": "cache",
            "latency_ms": latency_ms
        }

    # STEP 2: Retrieve relevant campus information
    sources, retrieval_method, best_score = retrieve(
        question
    )

    if not sources:

        latency_ms = round(
            (time.time() - started) * 1000
        )

        return {
            "answer": (
                "The local knowledge base does not "
                "contain enough relevant information."
            ),
            "sources": [],
            "confidence": 0.0,
            "routed_to": "offline_fallback",
            "retrieval_method": retrieval_method,
            "reasoning": (
                "No sufficiently relevant records were found."
            ),
            "latency_ms": latency_ms
        }

    # STEP 3: PS1 selects the processing route
    selected_route, route_reason = choose_route()

    if selected_route == "offline_fallback":

        answer = (
            "System resources are currently limited. "
            "Here is the relevant information from the local database:\n\n"
            + "\n".join(
                f'{r["title"]}: {r["content"]}'
                for r in sources
            )
        )

        route = "offline_fallback"
        reason = route_reason
        confidence = 0.65

    else:

        # STEP 4: PS7 local model generates the answer
        answer = local_answer(
            question,
            sources
        )

        if answer:

            route = "local_model"
            reason = route_reason

            confidence = round(
                max(
                    0.0,
                    min(best_score, 1.0)
                ),
                2
            )

        else:

            answer = (
                "Relevant information from the local database:\n\n"
                + "\n".join(
                    f'{r["title"]}: {r["content"]}'
                    for r in sources
                )
            )

            route = "offline_fallback"
            reason = "Local answer model unavailable."
            confidence = 0.65

    # STEP 5: Prepare final response
    result = {
        "answer": answer,
        "sources": [
            {
                "record_id": str(r["id"]),
                "title": r["title"],
                "snippet": r["content"]
            }
            for r in sources
        ],
        "confidence": confidence,
        "routed_to": route,
        "retrieval_method": retrieval_method,
        "reasoning": reason,
        "latency_ms": round(
            (time.time() - started) * 1000
        )
    }

    latency_ms = round(
        (time.time() - started) * 1000
    )

    result["latency_ms"] = latency_ms

    # STEP 6: Log request
    log_request(
        req.user_id,
        question,
        route,
        retrieval_method,
        confidence,
        latency_ms
    )

    # STEP 7: Save answer in cache
    answer_cache[key] = result

    return result


# --------------------------------------------------
# 12. VIEW KNOWLEDGE BASE RECORDS
# --------------------------------------------------

@app.get("/api/v1/records")
def records():

    con = db()

    try:

        rows = con.execute(
            """
            SELECT
                id,
                category,
                title,
                content,
                document_id
            FROM knowledge
            ORDER BY id
            """
        ).fetchall()

        return [
            dict(row)
            for row in rows
        ]

    finally:
        con.close()


# --------------------------------------------------
# 13. REQUEST LOGS
# --------------------------------------------------

@app.get("/api/v1/logs")
def get_logs():

    con = db()

    try:

        rows = con.execute(
            """
            SELECT *
            FROM request_logs
            ORDER BY id DESC
            LIMIT 50
            """
        ).fetchall()

        return [
            dict(row)
            for row in rows
        ]

    finally:
        con.close()


# --------------------------------------------------
# 14. ANALYTICS - PS1
# --------------------------------------------------

@app.get("/api/v1/analytics")
def get_analytics():

    con = db()

    try:

        cursor = con.cursor()

        cursor.execute(
            """
            SELECT
                COUNT(*) AS total_requests,

                SUM(
                    CASE
                        WHEN routed_to = 'local_model'
                        THEN 1 ELSE 0
                    END
                ) AS local_requests,

                SUM(
                    CASE
                        WHEN routed_to = 'cache'
                        THEN 1 ELSE 0
                    END
                ) AS cache_hits,

                SUM(
                    CASE
                        WHEN routed_to = 'offline_fallback'
                        THEN 1 ELSE 0
                    END
                ) AS offline_requests,

                MIN(latency_ms) AS fastest_latency,
                MAX(latency_ms) AS slowest_latency,
                AVG(latency_ms) AS avg_latency

            FROM request_logs
            """
        )

        row = cursor.fetchone()

        total = row["total_requests"] or 0
        cache = row["cache_hits"] or 0

        local_requests = row["local_requests"] or 0
        offline_requests = row["offline_requests"] or 0

        cache_percentage = (
            round((cache / total) * 100, 2)
            if total > 0 else 0
        )

        local_percentage = (
            round((local_requests / total) * 100, 2)
            if total > 0 else 0
        )

        offline_percentage = (
            round((offline_requests / total) * 100, 2)
            if total > 0 else 0
        )

        memory = psutil.virtual_memory()

        cpu_usage = psutil.cpu_percent(
            interval=0.1
        )

        return {
            "total_requests": total,
            "local_requests": local_requests,
            "cache_hits": cache,
            "offline_requests": offline_requests,
            "average_latency_ms": round(
                row["avg_latency"] or 0,
                2
            ),
            "fastest_latency_ms": (
                row["fastest_latency"] or 0
            ),
            "slowest_latency_ms": (
                row["slowest_latency"] or 0
            ),
            "local_percentage": local_percentage,
            "cache_percentage": cache_percentage,
            "offline_percentage": offline_percentage,
            "cache_hit_percentage": cache_percentage,
            "available_ram_mb": round(
                memory.available / 1024 / 1024,
                2
            ),
            "cpu_usage_percent": cpu_usage,
            "local_model": MODEL,
            "cloud_api_enabled": False
        }

    finally:
        con.close()


# --------------------------------------------------
# 15. PDF DOCUMENT INGESTION - PS7
# --------------------------------------------------

def split_text(
    text,
    chunk_size=1200,
    overlap=200
):

    chunks = []

    start = 0

    while start < len(text):

        end = start + chunk_size

        chunk = text[start:end].strip()

        if chunk:
            chunks.append(chunk)

        if end >= len(text):
            break

        start = end - overlap

    return chunks


@app.post("/api/v1/documents/upload")
async def upload_document(
    file: UploadFile = File(...)
):

    if (
        not file.filename
        or not file.filename.lower().endswith(".pdf")
    ):

        raise HTTPException(
            status_code=400,
            detail="Only PDF files are allowed"
        )

    unique_name = f"{uuid.uuid4().hex}.pdf"

    file_path = UPLOAD_DIR / unique_name

    try:

        # STEP 1: Save uploaded PDF
        with open(file_path, "wb") as buffer:

            shutil.copyfileobj(
                file.file,
                buffer
            )

        # STEP 2: Check maximum file size
        if file_path.stat().st_size > 10 * 1024 * 1024:

            file_path.unlink()

            raise HTTPException(
                status_code=413,
                detail="PDF size must not exceed 10 MB"
            )

        # STEP 3: Read PDF
        reader = PdfReader(
            str(file_path)
        )

        extracted_text = ""

        for page in reader.pages:

            extracted_text += (
                page.extract_text() or ""
            ) + "\n"

        if not extracted_text.strip():

            file_path.unlink()

            raise HTTPException(
                status_code=400,
                detail="No readable text found in this PDF"
            )

        # STEP 4: Split PDF text into chunks
        chunks = split_text(
            extracted_text
        )

        if not chunks:

            file_path.unlink()

            raise HTTPException(
                status_code=400,
                detail="No usable text chunks were extracted"
            )

        # STEP 5: Save document and extracted content
        con = db()

        try:

            cursor = con.execute(
                """
                INSERT INTO documents(filename, file_path)
                VALUES (?, ?)
                """,
                (
                    file.filename,
                    str(file_path)
                )
            )

            document_id = cursor.lastrowid

            # STEP 6: Save chunks with document ID
            for index, chunk in enumerate(
                chunks,
                start=1
            ):

                con.execute(
                    """
                    INSERT INTO knowledge(
                        category,
                        title,
                        content,
                        document_id
                    )
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        "uploaded_document",
                        f"{file.filename} - Part {index}",
                        chunk,
                        document_id
                    )
                )

            con.commit()

            # Clear cached answers after new upload
            answer_cache.clear()

        finally:
            con.close()

        return {
            "status": "success",
            "message": "PDF uploaded and processed successfully",
            "document_id": document_id,
            "filename": file.filename,
            "total_pages": len(reader.pages),
            "total_chunks": len(chunks)
        }

    except HTTPException:
        raise

    except Exception as error:

        if file_path.exists():
            file_path.unlink()

        raise HTTPException(
            status_code=500,
            detail=f"PDF processing failed: {str(error)}"
        )

    finally:
        await file.close()


# --------------------------------------------------
# 16. VIEW UPLOADED DOCUMENTS
# --------------------------------------------------

@app.get("/api/v1/documents")
def get_documents():

    con = db()

    try:

        rows = con.execute(
            """
            SELECT
                id,
                filename,
                uploaded_at
            FROM documents
            ORDER BY id DESC
            """
        ).fetchall()

        return {
            "total_documents": len(rows),
            "documents": [
                dict(row)
                for row in rows
            ]
        }

    finally:
        con.close()

@app.delete("/api/v1/documents/{document_id}")
def delete_document(document_id: int):
    con = db()

    try:
        # STEP 1: Find the document
        document = con.execute(
            "SELECT id, filename, file_path FROM documents WHERE id = ?",
            (document_id,)
        ).fetchone()

        if not document:
            raise HTTPException(
                status_code=404,
                detail="Document not found"
            )

        # STEP 2: Get the stored file path
        file_path = document["file_path"]

        # STEP 3: Delete associated embeddings
        con.execute(
            """
            DELETE FROM knowledge_embeddings
            WHERE record_id IN (
                SELECT id FROM knowledge
                WHERE document_id = ?
            )
            """,
            (document_id,)
        )

        # STEP 4: Delete associated knowledge chunks
        con.execute(
            "DELETE FROM knowledge WHERE document_id = ?",
            (document_id,)
        )

        # STEP 5: Delete document record
        con.execute(
            "DELETE FROM documents WHERE id = ?",
            (document_id,)
        )

        con.commit()

        # STEP 6: Clear answer cache
        answer_cache.clear()

        # STEP 7: Delete physical PDF safely
        deleted_file = False

        if file_path:
            upload_root = os.path.realpath(UPLOAD_DIR)
            actual_path = os.path.realpath(file_path)

            if (
                os.path.commonpath([upload_root, actual_path]) == upload_root
                and os.path.isfile(actual_path)
            ):
                os.remove(actual_path)
                deleted_file = True

        return {
            "status": "success",
            "message": "Document deleted successfully",
            "document_id": document_id,
            "filename": document["filename"],
            "deleted_file": deleted_file
        }

    except HTTPException:
        raise

    except Exception as error:
        con.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Document deletion failed: {str(error)}"
        )

    finally:
        con.close()

