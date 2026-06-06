# PDF Buddy — AI Study Assistant

A Streamlit application that turns PDF documents into a full study kit using Google's Gemini API. Upload a PDF and automatically get notes, flashcards, MCQs, viva questions, and a chat assistant.

## Features

- **PDF upload** — Drag and drop or browse for PDF files
- **Text extraction** — Reads text from every page using PyPDF2
- **Auto-generated study kit** — On upload, Gemini creates:
  - **Summary** — Concise markdown study notes
  - **Flashcards** — 10 term/concept cards
  - **MCQs** — 8 multiple-choice questions with answer checking
  - **Viva questions** — 8 interview-style Q&As with model answers
  - **Smart Revision** — 5-minute notes, one-night cram sheet, formulas/definitions, and probable exam questions
- **Explain Like I'm 5** — One-click simple explanations of difficult concepts with real-life examples
- **Ask Questions** — Chat with your document (original PDF Q&A)
- **Tabbed UI** — Dedicated tabs for each study mode
- **Secure API key** — Enter your Gemini key in the sidebar (password field)
- **Error handling** — Clear messages for invalid PDFs, missing keys, and API errors

## Prerequisites

- Python 3.9 or higher
- A [Google Gemini API key](https://aistudio.google.com/apikey) (free tier available)

## Installation

1. Clone or download this project, then open a terminal in the project folder.

2. Create and activate a virtual environment (recommended):

   ```bash
   python -m venv venv

   # Windows
   venv\Scripts\activate

   # macOS / Linux
   source venv/bin/activate
   ```

3. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

## Usage

Start the application:

```bash
streamlit run app.py
```

Your browser will open automatically. If it doesn't, go to `http://localhost:8501`.

1. Enter your **Gemini API key** in the sidebar.
2. **Upload** a PDF file — study materials generate automatically.
3. Use the tabs: **Summary**, **Flashcards**, **MCQs**, **Viva Questions**, **Smart Revision**, **Ask Questions**.
4. Use **Regenerate study materials** in the sidebar to create a fresh set.

## Project structure

```
pdf-buddy/
├── app.py              # Main Streamlit application
├── requirements.txt    # Python dependencies
├── README.md           # This file
└── .gitignore
```

## Notes

- Text extraction works best on PDFs with selectable text. Scanned image-only PDFs may return no text.
- Large PDFs are sent as context to Gemini; very long documents may hit model token limits.
- Your API key is stored only in the browser session and is never written to disk.

## License

MIT
