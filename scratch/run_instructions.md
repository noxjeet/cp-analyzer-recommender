# Running the CP Training Coach on Localhost

This scratchpad contains instructions for setting up the environment and running the **Competitive Programming Training Coach** on your local machine.

---

## Prerequisites

1. **Python 3.8+** installed and added to your system PATH.
2. **Git** (optional, for version control).

---

## Step-by-Step Setup & Execution

### 1. Open the Terminal
Open **PowerShell** or **Command Prompt** (cmd) and navigate to the project directory:
```powershell
cd "c:\Users\jeeta\OneDrive\Desktop\Code\Projects\cp-analyzer-recommender"
```

### 2. Activate the Virtual Environment
A virtual environment (`venv`) is already present in the workspace. Activate it using the Windows-specific activation script:

* **In PowerShell:**
  ```powershell
  .\venv\Scripts\Activate.ps1
  ```
  *(If you get a permission error, run `Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope Process` first)*

* **In Command Prompt (cmd):**
  ```cmd
  venv\Scripts\activate.bat
  ```

Once activated, your terminal prompt will be prefixed with `(venv)`.

### 3. Verify Dependencies
To ensure all required packages (Streamlit, Plotly, Pandas, requests, etc.) are installed, run:
```powershell
pip install -r requirements.txt
```

### 4. Run the Streamlit Application
Start the Streamlit server:
```powershell
python -m streamlit run app/streamlit_app.py
```

### 5. Access the App
Once the server starts successfully, it will display the local URL. Open your web browser and navigate to:
* **URL:** [http://localhost:8501](http://localhost:8501)

---

## Troubleshooting & Tips

* **Port Already in Use:** If port `8501` is taken, Streamlit will automatically try `8502`, `8503`, etc. Check the console output for the correct URL.
* **Force a Specific Port:** You can bind the app to a specific port (e.g. 8501) using:
  ```powershell
  python -m streamlit run app/streamlit_app.py --server.port 8501
  ```
* **Offline Catalog Caching:** The Codeforces problem catalog is cached locally with Streamlit's `@st.cache_data` (TTL = 1 hour) to reduce loading times and prevent API rate-limit throttling.
