This is a comprehensive, low-level implementation plan designed for a developer using AI assistance (like Gemini) to build the **Global-SNL-Intel** project.

The plan follows a **"Backend First, Frontend Second"** approach. We will build the engine, ensure it works with print statements, and then wrap the user interface around it.

### **How to use this plan:**

1. **Copy a single Subtask** (e.g., Task 1.1) into your AI chat.
2. **Ask the AI** to generate the code for that specific subtask.
3. **Run the code** and verify it works.
4. **Mark it off** and move to the next dependency.

---

# 📅 Project Implementation Plan: Global-SNL-Intel

## **Phase 1: Foundation & Environment (The Setup)**

**Goal:** Initialize the project, set up the folder structure, and prove we can talk to Google Gemini.

### **Task 1.1: Environment Initialization**

* **ID:** 1.1
* **Prerequisites:** None
* **Context:** Set up the workspace. We need a clean Python environment to avoid version conflicts.
* **Subtasks:**
* [ ] Install VS Code and Python 3.10+.
* [ ] Create a project folder named `snl-weekly`.
* [ ] Create a virtual environment: `python -m venv venv`.
* [ ] Activate the environment (Windows: `venv\Scripts\activate`, Mac/Linux: `source venv/bin/activate`).
* [x] Create a `requirements.txt` file.
* [x] Add libraries to `requirements.txt`: `streamlit`, `google-generativeai`, `feedparser`, `python-dotenv`, `beautifulsoup4`.
* [ ] Install dependencies: `pip install -r requirements.txt`.



### **Task 1.2: API Connectivity Test**

* **ID:** 1.2
* **Prerequisites:** 1.1
* **Context:** Securely store the API key and run a "Hello World" to Gemini to ensure the account works and safety settings are configured correctly for "dark humor".
* **Subtasks:**
* [ ] Create a `.env` file in the root folder and add `GOOGLE_API_KEY=your_key_here`.
* [x] Create `test_api.py`.
* [x] Write code to load the `.env` variable.
* [x] Initialize `genai.GenerativeModel` with the specific **Safety Settings** (block only high) defined in the PRD.
* [x] Send a test prompt: "Tell me a dark joke about programming."
* [x] Print the response to the terminal. verify it is not blocked.



---

## **Phase 2: The Global Radar (Data Ingestion)**

**Goal:** Build the mechanism to fetch raw news from the world without using the AI yet.

### **Task 2.1: RSS URL Builder**

* **ID:** 2.1
* **Prerequisites:** 1.1
* **Context:** We need to generate the correct Google News RSS URLs based on the 6 verticals (Tech, AI, Society, etc.) and the "Lookback Window".
* **Subtasks:**
* [x] Create `news_fetcher.py`.
* [x] Write a function `get_lookback_hours()` that checks the current day of the week (Mon=72h, Wed/Fri=48h, else=24h).
* [x] Write a function `build_rss_urls(hours)` that returns a dictionary of 6 URLs.
* [x] Use the query format: `https://news.google.com/rss/search?q={CATEGORY}+when:{HOURS}h&ceid=US:en&hl=en-US&gl=US`.



### **Task 2.2: The Fetcher Logic**

* **ID:** 2.2
* **Prerequisites:** 2.1
* **Context:** Use `feedparser` to download the XML data from the URLs and convert it into a clean Python list (JSON-ready).
* **Subtasks:**
* [x] Import `feedparser` in `news_fetcher.py`.
* [x] Write a function `fetch_news_batch()` that loops through the 6 URLs.
* [x] For each URL, parse the feed and extract the top 5 entries.
* [x] Extract fields: `title`, `link`, `published`, and `summary`.
* [x] Store results in a list of dictionaries, adding a `category` tag to each item.
* [x] Add a `if __name__ == "__main__":` block to print the raw news to the console to verify.



---

## **Phase 3: The Brain (AI Logic)**

**Goal:** Connect the raw data to Gemini to perform the "Tragedy Check" and the "Roasting".

### **Task 3.1: The Tragedy Filter (Safety First)**

* **ID:** 3.1
* **Prerequisites:** 1.2, 2.2
* **Context:** Before generating jokes, we must identify dangerous news. This prevents the bot from making fun of disasters.
* **Subtasks:**
* [x] Create `safety_check.py`.
* [x] Define a list of hard-coded keywords: `['death', 'killed', 'died', 'earthquake', 'crash', 'mourning']`.
* [x] Write a function `check_tragedy_keywords(news_item)` that returns `True` if a keyword is found in the title.
* [x] (Optional MVP Step) Add a simple AI verify function `verify_tragedy_with_ai(title)` that asks Gemini "Is this a tragic event with mass casualties? Yes/No" for edge cases.



### **Task 3.2: The Roast Engine (Prompt Engineering)**

* **ID:** 3.2
* **Prerequisites:** 1.2, 3.1
* **Context:** The core value. Convert news into 4chan-style greentext and valid JSON.
* **Subtasks:**
* [x] Create `ai_engine.py`.
* [x] Define the `JokeResult` TypedDict or schema (Title, Greentext, GodReply, ImagePrompt).
* [x] Write the System Prompt: "You are a 4chan user. Write greentext. Be cynical."
* [x] Write `generate_jokes_batch(news_list)` that takes the clean news list from Task 2.2.
* [x] Send the data to Gemini 1.5 Flash using `response_schema` to force JSON output.
* [x] Return the structured JSON data.



### **Task 3.3: Integration Test (Backend)**

* **ID:** 3.3
* **Prerequisites:** 2.2, 3.2
* **Context:** Connect the Fetcher to the Engine without a UI.
* **Subtasks:**
* [x] Create `main_backend.py`.
* [x] Call `fetch_news_batch()`.
* [x] Run the result through `check_tragedy_keywords()`. Separate into `safe_news` and `tragedy_news`.
* [x] Pass `safe_news` to `generate_jokes_batch()`.
* [x] Save the final result to a file named `daily_content.json` (This acts as our "database").



---

## **Phase 4: The Interface (Streamlit Dashboard)**

**Goal:** Create the visual tool for the human editor.

### **Task 4.1: Basic Layout & State**

* **ID:** 4.1
* **Prerequisites:** 1.1
* **Context:** Set up the empty frame of the website.
* **Subtasks:**
* [x] Create `app.py`.
* [x] Import `streamlit`.
* [x] Set page config (Wide layout, Title: "Global SNL Intel").
* [x] Create a "Session State" variable to hold our data so it doesn't vanish when we click buttons. `if 'news_data' not in st.session_state: st.session_state.news_data = []`.



### **Task 4.2: Triggering the Engine**

* **ID:** 4.2
* **Prerequisites:** 3.3, 4.1
* **Context:** Add a button to run the backend logic we built in Phase 3.
* **Subtasks:**
* [x] Add a sidebar button: "Fetch & Roast News".
* [x] On click, show a spinner (`st.spinner`).
* [x] Call the backend functions to get fresh data.
* [x] Store the result in `st.session_state.news_data`.



### **Task 4.3: Displaying The "Red Alert"**

* **ID:** 4.3
* **Prerequisites:** 3.1, 4.2
* **Context:** Show the safety warning at the top if tragedies were found.
* **Subtasks:**
* [x] Check if `tragedy_news` exists in the session state.
* [x] If yes, verify `st.error` creates a red banner listing the tragic titles.
* [x] Add a divider below the alert.



### **Task 4.4: The Selection Grid**

* **ID:** 4.4
* **Prerequisites:** 4.2
* **Context:** Display the 6 categories and the generated jokes. Allow selection.
* **Subtasks:**
* [x] Create tabs for the 6 categories using `st.tabs`.
* [x] Inside each tab, loop through the news items for that category.
* [x] For each item, display: Title, Greentext, God Reply.
* [x] Add a checkbox `st.checkbox("Select this")` for each item.
* [x] Track the count of selected items (Goal: 10).



---

## **Phase 5: Video & Export (Advanced Features)**

**Goal:** Generate the scripts and export the final HTML.

### **Task 5.1: Video Script Generator Logic**

* **ID:** 5.1
* **Prerequisites:** 3.2 (AI setup)
* **Context:** Generate 3 distinct script personas for one specific news item.
* **Subtasks:**
* [x] Update `ai_engine.py`.
* [x] Write `generate_video_scripts(single_news_item)`.
* [x] Create prompts for 3 personas: "Conspiracy Theorist", "Angry Host", "Apathetic Alien".
* [x] Force output as a JSON list of objects containing `visual_prompt` and `audio_line`.



### **Task 5.2: Video Script UI**

* **ID:** 5.2
* **Prerequisites:** 4.4, 5.1
* **Context:** Allow user to pick the video topic or swap it.
* **Subtasks:**
* [x] In `app.py`, add a "Video Generation" section below the news grid.
* [x] Add a dropdown menu populated with the titles of all 30 news items. Default to the longest one.
* [x] Add a "Generate Script" button.
* [x] Display the 3 returned script variants in columns using `st.columns(3)`.



### **Task 5.3: HTML Export**

* **ID:** 5.3
* **Prerequisites:** 4.4
* **Context:** Format the selected text jokes into the specific "Clean" CSS style for WeChat.
* **Subtasks:**
* [x] Create `export_utils.py`.
* [x] Write a function that takes the selected 10 items.
* [x] Wrap them in HTML strings with inline CSS (Black/White style, center aligned).
* [x] In `app.py`, add a section to display the raw HTML in a `st.code` block for easy copying.



---

## **Phase 6: Polish & Launch**

**Goal:** Make it robust and easy to use.

### **Task 6.1: Error Handling**

* **ID:** 6.1
* **Prerequisites:** 4.1
* **Context:** Ensure the app doesn't crash if Google News is down or API fails.
* **Subtasks:**
* [x] Wrap API calls in `try...except` blocks.
* [x] Display friendly `st.error("API connection failed, try again")` messages.



### **Task 6.2: README & Run Script**

* **ID:** 6.2
* **Prerequisites:** All
* **Context:** Documentation for your future self.
* **Subtasks:**
* [x] Create a `README.md` listing the install steps.
* [x] Create a `run.bat` (Windows) or `run.sh` (Mac) that activates the venv and runs `streamlit run app.py` with one double-click.

