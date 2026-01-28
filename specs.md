Here is the comprehensive Product Requirements Document (PRD) for your project, synthesized from our entire planning session.

# PRD: Project Global-SNL-Intel (AI Black Humor Workflow)

**Version:** 1.0
**Date:** 2026-01-22
**Status:** Approved for Development

---

## 1. Project Overview

**Vision**
To build a "Human-in-the-loop" automated content intelligence agency. The system acts as a global news radar that filters world events and transforms them into high-quality, "4chan-style" black humor, British satire, and "SNL-style" video scripts.

**Value Proposition**
Drastically reduce the cognitive load of creative writing for a satirical WeChat Official Account. The system handles data aggregation, initial joke writing, and script structuring, allowing the human editor to focus solely on selection and final polish.

**Target Audience**
Readers who enjoy dark humor, internet memes, British sarcasm, and satirical commentary on global tech, society, and politics.

---

## 2. Core Requirements

* **Global Data Scope:** Must ingest news globally, not just domestically, across 6 specific verticals.
* **Time-Sensitive Logic:**
* Monday 20:00: Fetch past 72 hours.
* Wednesday/Friday 20:00: Fetch past 48 hours.


* **Stylized Output:**
* Text: 4chan Greentext format (`> be me`), cynical, offensive-but-funny.
* Visuals: South Park / Rick and Morty style vector art prompts.


* **Safety Mechanism:** A "Sentiment Circuit Breaker" to prevent mocking tragedies (mass casualties/natural disasters).
* **Production-Ready:** Video scripts must be formatted as structured tables (Visual Prompt + Audio) for immediate use in video generation tools.

---

## 3. Core Features

### 3.1 Global News Radar

* **Source:** Google News RSS Feeds.
* **Verticals:** Entertainment, World News, Society, Technology, Automotive, AI.
* **Volume:** Top 5 stories per vertical (Total 30 raw items).

### 3.2 The "Roast" Engine (LLM Processing)

* **Model:** Google Gemini 1.5 Flash (via API).
* **Transformation:** Converts standard news summaries into:
* **Greentext Joke:** 4chan style narrative.
* **God Reply:** A witty one-liner or punchline.
* **Image Prompt:** Description for a satirical cartoon style image.



### 3.3 Tragedy Alert System (Safety)

* **Keyword Filter:** Scans for keywords like "Earthquake", "Crash", "Death toll", "Mourning".
* **AI Double-Check:** Secondary verification to distinguish between "metaphorical death" (e.g., "Apple killed the headphone jack") and "actual death".
* **UI Alert:** Displays a red warning banner in the dashboard if high-risk events are detected.

### 3.4 Interactive Dashboard (Streamlit)

* **Selection Mode:** Displays 30 generated items; allows user to tick checkboxes to select the best 10.
* **Editor:** WYSIWYG editing for text corrections.
* **Visual Prompt Assist:** Displays AI-generated image prompts for manual copying to Flux/Midjourney.

### 3.5 Dynamic Video Script Generator

* **Auto-Selection:** System highlights the "Biggest Story" of the batch.
* **Multi-Perspective:** Generates 3 script variants for that story:
1. *Variant A:* Conspiracy Theorist.
2. *Variant B:* Raging/Cynical Host.
3. *Variant C:* Apathetic Robot/Alien.


* **Swap Mechanism:** "I don't like this news" button allowing the user to swap the video topic to one of the other 29 stories.

---

## 4. Core Components (Data Structures)

**1. Input Data (News Item)**

```json
{
  "category": "Tech",
  "title": "OpenAI releases new model",
  "link": "http://...",
  "published": "2026-01-21",
  "summary": "..."
}

```

**2. Processed Output (Joke Result)**

```json
{
  "news_title_cn": "OpenAI 发布新模型",
  "greentext_joke": "> be me\n> ai researcher...",
  "god_reply": "Sam Altman is just building Skynet with extra steps.",
  "image_prompt": "South Park style, Sam Altman holding a glowing orb...",
  "safety_flag": false
}

```

**3. Video Script (Video Result)**

```json
{
  "perspective": "Conspiracy",
  "script_lines": [
    {"visual": "Close up of angry host", "audio": "They say it's safety, but it's control!"},
    {"visual": "Server room burning", "audio": "Look at the data centers!"}
  ]
}

```

---

## 5. App / User Flow

1. **Trigger:** User launches `run.py` (or Streamlit app).
2. **Date Check:** System calculates `lookback_hours` (48h or 72h) based on current day.
3. **Fetch & Filter:**
* Python fetches RSS feeds.
* **Tragedy Check:** If keyword match found -> Add to "Red Alert List".


4. **Batch Generation:** Gemini API processes safe news into jokes (concurrently).
5. **Dashboard Load:**
* **Top Banner:** If tragedies exist, show RED ALERT.
* **Main Area:** Show 6 categories x 5 items.


6. **Human Review:**
* User reads jokes.
* User selects ~10 items for the article.
* User edits text if necessary.


7. **Video Generation:**
* System presents "Video Candidate".
* User accepts or swaps news topic.
* Gemini generates 3 script variants.


8. **Export:**
* System renders HTML for WeChat (Draft).
* System exports Script Table (CSV) for video production.



---

## 6. Tech Stack

* **Language:** Python 3.10+
* **Frontend Framework:** **Streamlit** (for rapid dashboard development).
* **AI Model (LLM):** **Google Gemini 1.5 Flash** (via `google-generativeai`).
* *Reasoning:* Large context window, JSON mode, cost-effective, adjustable safety settings.


* **Data Ingestion:** `feedparser` (for RSS handling).
* **Image Generation:** **Prompt Assist Only** (System generates prompts; User generates images manually via Flux/MJ to save API costs).
* **Deployment:** Cloud Native logic (API calls), running on Local Machine (MVP).

---

## 7. Implementation Plan

### Phase 1: The "Hello World" (Day 1)

* **Goal:** Successfully call Gemini API with reduced safety settings.
* **Task:** Install `google-generativeai`, setup API Key, write script to generate one "offensive" joke from a hardcoded string.

### Phase 2: The Global Tentacles (Day 2-3)

* **Goal:** Fetch real data using RSS.
* **Task:** Implement `feedparser`. Write logic for `get_lookback_window()`. Build the 6 RSS URLs for Google News. Filter Top 5 per category.

### Phase 3: The Brain & Safety (Day 4-5)

* **Goal:** Prompt Engineering & Tragedy Filter.
* **Task:**
* Refine the "4chan Greentext" System Prompt.
* Implement `generate_dark_humor(news_list)`.
* Implement `check_tragedy(news_list)` keyword filter.



### Phase 4: The Interface (Streamlit) (Day 6-7)

* **Goal:** Visual Dashboard.
* **Task:**
* Build layout: Red Alert Banner -> Tabbed Categories -> News Cards.
* Add "Select" checkboxes.
* Add "Regenerate" button (optional).



### Phase 5: Video Logic & Export (Day 8-9)

* **Goal:** The "Big Story" Processor.
* **Task:**
* Logic to pick the longest/most detailed news item as default video topic.
* Dropdown menu to swap video topic.
* Prompt engineering for the 3 persona scripts.
* Final HTML template generation for WeChat copy-paste.