
import html
import io
import json
import re
import streamlit as st
from google import genai
from PyPDF2 import PdfReader

# ---------------------------------------------------------------------------
# Page config
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="PDF Buddy — AI Study Assistant",
    page_icon="📚",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------------------------------------------------------------------------
# Custom styling
# ---------------------------------------------------------------------------
st.markdown(
    """
    <style>
        .main-header {
            font-size: 2.4rem;
            font-weight: 700;
            background: linear-gradient(90deg, #4f46e5, #7c3aed);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            margin-bottom: 0.25rem;
        }
        .sub-header {
            color: #64748b;
            font-size: 1.05rem;
            margin-bottom: 1.5rem;
        }
        .stat-card {
            background: linear-gradient(135deg, #f8fafc 0%, #f1f5f9 100%);
            border: 1px solid #e2e8f0;
            border-radius: 12px;
            padding: 1rem 1.25rem;
            text-align: center;
        }
        .stat-value {
            font-size: 1.5rem;
            font-weight: 700;
            color: #4f46e5;
        }
        .stat-label {
            font-size: 0.85rem;
            color: #64748b;
            margin-top: 0.25rem;
        }
        .flashcard {
            background: linear-gradient(135deg, #eef2ff 0%, #e0e7ff 100%);
            border: 1px solid #c7d2fe;
            border-radius: 14px;
            padding: 1.25rem;
            min-height: 120px;
            margin-bottom: 0.75rem;
        }
        .flashcard-front {
            font-weight: 600;
            color: #3730a3;
            font-size: 1rem;
        }
        .flashcard-back {
            color: #475569;
            font-size: 0.95rem;
            margin-top: 0.75rem;
            padding-top: 0.75rem;
            border-top: 1px dashed #a5b4fc;
        }
        .revision-section {
            background: linear-gradient(135deg, #faf5ff 0%, #f5f3ff 100%);
            border: 1px solid #ddd6fe;
            border-radius: 14px;
            padding: 1.25rem 1.5rem;
            margin-bottom: 1.25rem;
        }
        .revision-section h4 {
            color: #5b21b6;
            margin-top: 0;
            margin-bottom: 0.75rem;
        }
        .formula-item {
            background: #fff;
            border-left: 3px solid #7c3aed;
            border-radius: 0 8px 8px 0;
            padding: 0.75rem 1rem;
            margin-bottom: 0.5rem;
        }
        div[data-testid="stSidebar"] {
            background: linear-gradient(180deg, #1e1b4b 0%, #312e81 100%);
        }
        div[data-testid="stSidebar"] * {
            color: #e2e8f0 !important;
        }
        div[data-testid="stSidebar"] .stTextInput input {
            background-color: rgba(255,255,255,0.1) !important;
            border: 1px solid rgba(255,255,255,0.2) !important;
            color: #fff !important;
        }
        .block-container {
            padding-top: 2rem;
        }
        .stTabs [data-baseweb="tab-list"] {
            gap: 8px;
        }
        .stTabs [data-baseweb="tab"] {
            border-radius: 8px 8px 0 0;
            padding: 10px 20px;
            font-weight: 600;
        }
    </style>
    """,
    unsafe_allow_html=True,
)

# ---------------------------------------------------------------------------
# Session state defaults
# ---------------------------------------------------------------------------
DEFAULTS = {
    "pdf_text": "",
    "pdf_name": "",
    "chat_history": [],
    "study_materials": None,
    "study_source": "",
    "study_error": "",
    "mcq_answers": {},
    "mcq_submitted": False,
    "eli5_explanation": "",
    "eli5_source": "",
}
for key, value in DEFAULTS.items():
    if key not in st.session_state:
        st.session_state[key] = value

MAX_CONTEXT_CHARS = 80_000


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def extract_text_from_pdf(uploaded_file: io.BytesIO) -> str:
    """Extract all text from an uploaded PDF file."""
    reader = PdfReader(uploaded_file)
    if len(reader.pages) == 0:
        raise ValueError("The PDF has no pages.")

    pages_text = []
    for page in reader.pages:
        text = page.extract_text()
        if text and text.strip():
            pages_text.append(text.strip())

    if not pages_text:
        raise ValueError(
            "No readable text found. The PDF may be scanned images or empty."
        )

    return "\n\n".join(pages_text)


def truncate_context(text: str) -> str:
    """Trim very long documents to stay within model context limits."""
    if len(text) <= MAX_CONTEXT_CHARS:
        return text
    return text[:MAX_CONTEXT_CHARS] + "\n\n[... content truncated ...]"


def call_gemini(api_key: str, prompt: str) -> str:
    """Send a prompt to Gemini and return the text response."""
    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model="gemini-2.0-flash",
        contents=prompt,
    )
    if not response or not response.text:
        raise RuntimeError("Gemini returned an empty response. Please try again.")
    return response.text.strip()


def parse_json_response(text: str) -> dict:
    """Extract and parse JSON from a Gemini response."""
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    fenced = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.DOTALL)
    if fenced:
        return json.loads(fenced.group(1))

    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        return json.loads(text[start : end + 1])

    raise ValueError("Could not parse study materials from the AI response.")


def handle_gemini_error(exc: Exception) -> None:
    """Display a user-friendly error for Gemini API failures."""
    error_msg = str(exc)
    if "API_KEY_INVALID" in error_msg or "invalid" in error_msg.lower():
        st.error("Invalid API key. Please check your Gemini API key in the sidebar.")
    elif "quota" in error_msg.lower() or "429" in error_msg:
        st.error("API quota exceeded. Please wait and try again later.")
    else:
        st.error(f"Something went wrong: {error_msg}")


def generate_study_materials(context: str, api_key: str) -> dict:
    """Generate summary, flashcards, MCQs, and viva questions in one call."""
    context = truncate_context(context)
    prompt = f"""You are an expert study assistant. Based on the PDF content below, create study materials.

Return ONLY valid JSON (no markdown fences, no extra text) with this exact structure:
{{
  "summary": "Concise study notes in markdown with ## headings and bullet points",
  "flashcards": [{{"front": "term or question", "back": "definition or answer"}}],
  "mcqs": [{{"question": "...", "options": ["A", "B", "C", "D"], "correct": 0}}],
  "viva": [{{"question": "...", "answer": "detailed model answer"}}]
}}

Requirements:
- summary: clear, concise notes covering all key concepts from the document
- flashcards: exactly 10 cards testing important terms and concepts
- mcqs: exactly 8 multiple-choice questions with 4 options each; "correct" is the 0-based index of the right option
- viva: exactly 8 interview/viva-style questions with thorough model answers

PDF Content:
---
{context}
---"""

    raw = call_gemini(api_key, prompt)
    data = parse_json_response(raw)

    for field in ("summary", "flashcards", "mcqs", "viva"):
        if field not in data:
            raise ValueError(f"Missing '{field}' in generated study materials.")

    return data


def generate_revision_materials(context: str, api_key: str) -> dict:
    """Generate smart revision content for exam prep."""
    context = truncate_context(context)
    prompt = f"""You are an expert exam coach. Based on the PDF content below, create smart revision materials.

Return ONLY valid JSON (no markdown fences, no extra text) with this exact structure:
{{
  "five_minute": "Ultra-condensed revision notes readable in ~5 minutes (markdown with bullet points)",
  "one_night": "Focused one-night-before-exam cram notes covering only the highest-yield topics (markdown)",
  "formulas_definitions": [{{"name": "term or formula name", "content": "definition, formula, or explanation"}}],
  "probable_questions": [{{"question": "likely exam question", "answer": "concise model answer"}}]
}}

Requirements:
- five_minute: shortest possible recap of the entire document's essentials
- one_night: prioritized study guide for last-night revision before an exam
- formulas_definitions: all important formulas, laws, and definitions from the document (at least 5 if applicable; if none exist, include key terms instead)
- probable_questions: exactly 10 most likely exam questions with brief model answers

PDF Content:
---
{context}
---"""

    raw = call_gemini(api_key, prompt)
    data = parse_json_response(raw)

    for field in ("five_minute", "one_night", "formulas_definitions", "probable_questions"):
        if field not in data:
            raise ValueError(f"Missing '{field}' in generated revision materials.")

    return data


def generate_eli5_explanation(context: str, api_key: str) -> str:
    """Explain difficult PDF concepts in very simple language with examples."""
    context = truncate_context(context)
    prompt = f"""You are a warm, patient teacher using the "Explain Like I'm 5" (ELI5) approach.

Read the PDF content below. Identify the 5–8 most difficult or important concepts and explain each one in very simple language.

For each concept use this markdown format:

## [Concept Name]
**Simple explanation:** 2–4 short sentences using everyday words only.
**Example:** One relatable real-life analogy or example (e.g. toys, food, playground, family).

Rules:
- No jargon; if a technical term is unavoidable, explain it immediately in plain words
- Use a friendly, encouraging tone
- Only cover concepts that appear in the document
- Make examples concrete and easy to picture

PDF Content:
---
{context}
---"""

    return call_gemini(api_key, prompt)


def ask_gemini(question: str, context: str, api_key: str) -> str:
    """Answer a user question based on PDF content."""
    context = truncate_context(context)
    prompt = f"""You are a helpful study assistant that answers questions based only on the provided PDF content.

If the answer cannot be found in the document, say so clearly instead of guessing.

PDF Content:
---
{context}
---

Question: {question}

Answer concisely and accurately based on the PDF content above."""

    return call_gemini(api_key, prompt)


def reset_session() -> None:
    """Clear all session data."""
    st.session_state.pdf_text = ""
    st.session_state.pdf_name = ""
    st.session_state.chat_history = []
    st.session_state.study_materials = None
    st.session_state.study_source = ""
    st.session_state.study_error = ""
    st.session_state.mcq_answers = {}
    st.session_state.mcq_submitted = False
    st.session_state.eli5_explanation = ""
    st.session_state.eli5_source = ""


def run_study_generation(api_key: str) -> None:
    """Generate study materials and store them in session state."""
    try:
        materials = generate_study_materials(st.session_state.pdf_text, api_key)
        materials["revision"] = generate_revision_materials(
            st.session_state.pdf_text, api_key
        )
        st.session_state.study_materials = materials
        st.session_state.study_source = st.session_state.pdf_name
        st.session_state.study_error = ""
        st.session_state.mcq_answers = {}
        st.session_state.mcq_submitted = False
    except Exception as exc:
        st.session_state.study_materials = None
        st.session_state.study_source = ""
        st.session_state.study_error = str(exc)
        raise


# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------
with st.sidebar:
    st.markdown("### ⚙️ Settings")
    st.markdown("Enter your Google Gemini API key to unlock all study features.")

    api_key = st.text_input(
        "Gemini API Key",
        type="password",
        placeholder="AIza...",
        help="Get a free key at https://aistudio.google.com/apikey",
    )

    st.divider()

    st.markdown("### 📖 How it works")
    st.markdown(
        """
        1. **Upload** a PDF study document
        2. **Auto-generate** notes, flashcards, MCQs, viva & revision
        3. **Study** across dedicated tabs
        4. **Ask** follow-up questions anytime
        """
    )

    st.divider()

    if st.session_state.pdf_name:
        st.markdown(f"**Active file:**  \n`{st.session_state.pdf_name}`")

        if api_key and st.session_state.pdf_text:
            if st.button("🔄 Regenerate study materials", use_container_width=True):
                with st.spinner("Regenerating..."):
                    try:
                        run_study_generation(api_key)
                        st.success("Study materials updated!")
                    except Exception as exc:
                        handle_gemini_error(exc)

        if st.button("Clear session", use_container_width=True):
            reset_session()
            st.rerun()

# ---------------------------------------------------------------------------
# Main content
# ---------------------------------------------------------------------------
st.markdown('<p class="main-header">📚 AI Study Assistant</p>', unsafe_allow_html=True)
st.markdown(
    '<p class="sub-header">Upload a PDF to auto-generate study notes, flashcards, MCQs, viva questions, and smart revision — powered by Google Gemini.</p>',
    unsafe_allow_html=True,
)

col_upload, col_stats = st.columns([2, 1])

with col_upload:
    uploaded_file = st.file_uploader(
        "Choose a PDF file",
        type=["pdf"],
        help="Only PDF files are supported.",
    )

with col_stats:
    if st.session_state.pdf_text:
        word_count = len(st.session_state.pdf_text.split())
        char_count = len(st.session_state.pdf_text)
        st.markdown(
            f"""
            <div class="stat-card">
                <div class="stat-value">{word_count:,}</div>
                <div class="stat-label">Words extracted</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.markdown(
            f"""
            <div class="stat-card" style="margin-top: 0.5rem;">
                <div class="stat-value">{char_count:,}</div>
                <div class="stat-label">Characters</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

# Process uploaded file
if uploaded_file is not None:
    if uploaded_file.name != st.session_state.pdf_name:
        with st.spinner("Extracting text from PDF..."):
            try:
                text = extract_text_from_pdf(uploaded_file)
                st.session_state.pdf_text = text
                st.session_state.pdf_name = uploaded_file.name
                st.session_state.chat_history = []
                st.session_state.study_materials = None
                st.session_state.study_source = ""
                st.session_state.study_error = ""
                st.session_state.mcq_answers = {}
                st.session_state.mcq_submitted = False
                st.session_state.eli5_explanation = ""
                st.session_state.eli5_source = ""
                st.success(f"Successfully extracted text from **{uploaded_file.name}**.")
            except ValueError as exc:
                st.error(str(exc))
                reset_session()
            except Exception as exc:
                st.error(f"Failed to read PDF: {exc}")
                reset_session()

# Auto-generate study materials when PDF is ready and API key is available
if (
    st.session_state.pdf_text
    and api_key
    and st.session_state.study_source != st.session_state.pdf_name
):
    with st.spinner("Generating study materials — summary, flashcards, MCQs, viva & smart revision..."):
        try:
            run_study_generation(api_key)
        except Exception as exc:
            handle_gemini_error(exc)

st.divider()

# ---------------------------------------------------------------------------
# Study tabs
# ---------------------------------------------------------------------------
if st.session_state.pdf_text:
    if not api_key:
        st.warning(
            "Enter your Gemini API key in the sidebar to generate study materials and use Q&A."
        )
    elif st.session_state.study_materials is None and not st.session_state.study_error:
        st.info("Study materials are being prepared...")
    elif st.session_state.study_materials is None and st.session_state.study_error:
        st.error(f"Failed to generate study materials: {st.session_state.study_error}")
        if st.button("Retry generation"):
            with st.spinner("Retrying..."):
                try:
                    run_study_generation(api_key)
                    st.rerun()
                except Exception as exc:
                    handle_gemini_error(exc)

    if st.session_state.study_materials:
        materials = st.session_state.study_materials

        tab_summary, tab_flash, tab_mcq, tab_viva, tab_revision, tab_chat = st.tabs(
            [
                "📝 Summary",
                "🃏 Flashcards",
                "✅ MCQs",
                "🎤 Viva Questions",
                "⚡ Smart Revision",
                "💬 Ask Questions",
            ]
        )

        # --- Summary ---
        with tab_summary:
            col_notes, col_eli5 = st.columns([3, 1])
            with col_notes:
                st.markdown("### Study Notes")
            with col_eli5:
                if st.button(
                    "🧒 Explain Like I'm 5",
                    use_container_width=True,
                    help="Simplify difficult concepts with everyday examples",
                ):
                    if not api_key:
                        st.warning("Enter your Gemini API key in the sidebar first.")
                    else:
                        with st.spinner("Simplifying difficult concepts..."):
                            try:
                                st.session_state.eli5_explanation = generate_eli5_explanation(
                                    st.session_state.pdf_text, api_key
                                )
                                st.session_state.eli5_source = st.session_state.pdf_name
                            except Exception as exc:
                                handle_gemini_error(exc)

            if (
                st.session_state.eli5_explanation
                and st.session_state.eli5_source == st.session_state.pdf_name
            ):
                with st.container(border=True):
                    st.subheader("🧒 Explain Like I'm 5")
                    st.caption("Difficult concepts explained in very simple language.")
                    st.markdown(st.session_state.eli5_explanation)

            st.markdown(materials["summary"])
            with st.expander("View raw extracted PDF text"):
                st.text_area(
                    "Source text",
                    value=st.session_state.pdf_text,
                    height=300,
                    disabled=True,
                    label_visibility="collapsed",
                )

        # --- Flashcards ---
        with tab_flash:
            st.markdown("### Flashcards")
            st.caption("Review key terms and concepts from your document.")
            cards = materials.get("flashcards", [])
            cols = st.columns(2)
            for i, card in enumerate(cards):
                front = html.escape(str(card.get("front", "")))
                back = html.escape(str(card.get("back", "")))
                with cols[i % 2]:
                    st.markdown(
                        f"""
                        <div class="flashcard">
                            <div class="flashcard-front">Q: {front}</div>
                            <div class="flashcard-back">A: {back}</div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )

        # --- MCQs ---
        with tab_mcq:
            st.markdown("### Multiple Choice Questions")
            st.caption("Select your answers, then check your score.")
            mcqs = materials.get("mcqs", [])

            for i, mcq in enumerate(mcqs):
                st.markdown(f"**{i + 1}. {mcq.get('question', '')}**")
                options = mcq.get("options", [])
                selected = st.radio(
                    f"mcq_{i}",
                    options,
                    key=f"mcq_radio_{i}",
                    index=None,
                    label_visibility="collapsed",
                )
                if selected is not None:
                    st.session_state.mcq_answers[i] = options.index(selected)

            col_btn, col_score = st.columns([1, 2])
            with col_btn:
                if st.button("Check answers", type="primary"):
                    st.session_state.mcq_submitted = True

            if st.session_state.mcq_submitted:
                correct = sum(
                    1
                    for i, mcq in enumerate(mcqs)
                    if st.session_state.mcq_answers.get(i) == mcq.get("correct")
                )
                total = len(mcqs)
                with col_score:
                    st.success(f"Score: **{correct}/{total}** ({100 * correct // total if total else 0}%)")

                for i, mcq in enumerate(mcqs):
                    user_ans = st.session_state.mcq_answers.get(i)
                    correct_idx = mcq.get("correct", 0)
                    options = mcq.get("options", [])
                    if user_ans == correct_idx:
                        st.markdown(f"✅ **Q{i + 1}:** Correct")
                    else:
                        given = options[user_ans] if user_ans is not None else "No answer"
                        right = options[correct_idx] if correct_idx < len(options) else "?"
                        st.markdown(
                            f"❌ **Q{i + 1}:** You chose *{given}* — correct: *{right}*"
                        )

        # --- Viva ---
        with tab_viva:
            st.markdown("### Viva / Interview Questions")
            st.caption("Practice oral exam questions with model answers.")
            for i, item in enumerate(materials.get("viva", [])):
                with st.expander(f"Q{i + 1}. {item.get('question', '')}", expanded=False):
                    st.markdown(item.get("answer", ""))

        # --- Smart Revision ---
        with tab_revision:
            revision = materials.get("revision", {})
            st.markdown("### Smart Revision")
            st.caption("Exam-focused revision packs generated from your document.")

            with st.container(border=True):
                st.subheader("⏱️ 5-Minute Revision Notes")
                st.markdown(revision.get("five_minute", "_Not available._"))

            with st.container(border=True):
                st.subheader("🌙 One-Night-Before-Exam Notes")
                st.markdown(revision.get("one_night", "_Not available._"))

            with st.container(border=True):
                st.subheader("📐 Important Formulas & Definitions")
                formulas = revision.get("formulas_definitions", [])
                if formulas:
                    for item in formulas:
                        name = html.escape(str(item.get("name", "")))
                        content = html.escape(str(item.get("content", "")))
                        st.markdown(
                            f'<div class="formula-item"><strong>{name}</strong><br>{content}</div>',
                            unsafe_allow_html=True,
                        )
                else:
                    st.markdown("_No formulas or definitions found in this document._")

            with st.container(border=True):
                st.subheader("🎯 Most Probable Exam Questions")
                probable = revision.get("probable_questions", [])
                if probable:
                    for i, item in enumerate(probable):
                        with st.expander(
                            f"Q{i + 1}. {item.get('question', '')}", expanded=False
                        ):
                            st.markdown(item.get("answer", ""))
                else:
                    st.markdown("_No exam questions generated._")

        # --- Ask Questions (chat) ---
        with tab_chat:
            if not api_key:
                st.warning("Please enter your Gemini API key in the sidebar.")
            else:
                for entry in st.session_state.chat_history:
                    with st.chat_message("user"):
                        st.markdown(entry["question"])
                    with st.chat_message("assistant"):
                        st.markdown(entry["answer"])

                question = st.chat_input("Ask a question about your PDF...")

                if question:
                    with st.chat_message("user"):
                        st.markdown(question)

                    with st.chat_message("assistant"):
                        with st.spinner("Thinking..."):
                            try:
                                answer = ask_gemini(
                                    question,
                                    st.session_state.pdf_text,
                                    api_key,
                                )
                                st.markdown(answer)
                                st.session_state.chat_history.append(
                                    {"question": question, "answer": answer}
                                )
                            except Exception as exc:
                                handle_gemini_error(exc)

elif not st.session_state.pdf_text:
    st.info("Upload a PDF file above to get started.")
