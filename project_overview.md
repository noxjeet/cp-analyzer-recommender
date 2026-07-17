# Codeforces CP Analyzer & Recommender - Project Overview

The **CP Analyzer & Recommender** is a command-line tool designed for competitive programmers to analyze their Codeforces profile, identify weak/unexplored topics, and receive tailored problem recommendations to help them level up.

```mermaid
graph TD
    A[User Inputs Handle] --> B[Fetch Codeforces API Data]
    B --> B1[user.info]
    B --> B2[user.status]
    B --> B3[problemset.problems]
    B1 & B2 & B3 --> C[Processor]
    C --> C1[Track Attempted & Solved problems]
    C --> C2[Build Problem Map]
    C2 --> D[Analyzer]
    C1 --> D
    D --> D1[Compute Max Solved Rating per tag]
    D --> D2[Rating-based Analysis]
    D --> D3[Rank-based Analysis]
    D2 & D3 --> E[Classify & Suppress]
    E --> F[Display CLI Results]
    E --> G[Recommender]
    G --> H[Suggest Deduplicated & Rating-Sorted Problems]
    H --> F
```

---

## Core Capabilities

### 1. Codeforces API Integration
The tool fetches data directly from the official Codeforces API endpoints (defined in [api.py](file:///c:/Users/jeeta/OneDrive/Desktop/Code/Projects/cp-analyzer-recommender/app/api.py)):
* `user.info`: Fetches the user's handle details (current rating, max rating, rank).
* `user.status`: Retrieves the user's submission history (verdicts, contest IDs, problem indices).
* `problemset.problems`: Loads the global list of all Codeforces problems (tags, ratings).

### 2. Submission Processing
In [processor.py](file:///c:/Users/jeeta/OneDrive/Desktop/Code/Projects/cp-analyzer-recommender/app/core/processor.py), submissions are processed to:
* Identify unique attempted and solved problem IDs (formatted as `contestId-index`, e.g., `1934-D2`).
* Count successful and failed attempts.
* Build a fast lookup map of problem metadata (tags and ratings).

### 3. Double-Axis Analysis
The analyzer in [analyzer.py](file:///c:/Users/jeeta/OneDrive/Desktop/Code/Projects/cp-analyzer-recommender/app/core/analyzer.py) performs two types of difficulty bucketing for each topic tag:
* **Analysis by Individual Ratings**: Groups problems by their exact difficulty rating (800, 900, ..., 3500).
* **Analysis by Codeforces Ranks**: Groups problems by rating ranges corresponding to Codeforces ranks (e.g. *Pupil* `[1200-1300]`, *Specialist* `[1400-1500]`, *Expert* `[1600-1800]`).

### 4. Smart Difficulty Classification & Suppression
For each topic + rating/rank pair, the analyzer calculates attempts, solves, and success rates, and then classifies them:
* **Unexplored Areas**: Topics where the user has attempted fewer than 5 unique problems.
* **Weak Areas**: Topics where the user has attempted 5 or more problems but solved less than 70% of them.
* **Mastery Suppression**: If a user has solved a problem of rating $R$ with a certain tag (e.g., a `dfs` problem rated 1400), the system suppresses all lower difficulty buckets ($\le R$) from showing up as weak or unexplored. This removes irrelevant suggestions (like recommending 800-rated `dfs` problems to a 1500-rated user).
* **Adaptive Boundary**: Only analyzes topics and ratings within `user_rating + 400` to keep recommendations realistic and achievable.

### 5. Polished Recommender
The recommender in [recommender.py](file:///c:/Users/jeeta/OneDrive/Desktop/Code/Projects/cp-analyzer-recommender/app/core/recommender.py) dynamically picks problems for the user:
* **Targeted Rating Ranges**: For a single rating bucket $R$, it pulls unsolved problems in the range $[R - 100, R]$. For rank ranges, it pulls within that range.
* **Fallbacks**: Prioritizes suggestions from weak areas. If weak areas are empty or have very few recommendations, it automatically supplements them with suggestions from unexplored categories.
* **Deduplication & Sorting**: Ensures the same problem is never recommended multiple times across different tags, and sorts the final list ascending by rating to form a progressive learning track.

---

## File Structure

The project code is organized as follows:

* [app/main.py](file:///c:/Users/jeeta/OneDrive/Desktop/Code/Projects/cp-analyzer-recommender/app/main.py): Entrypoint of the CLI application. Orchestrates user input, APIs, processing, analysis, and display.
* [app/api.py](file:///c:/Users/jeeta/OneDrive/Desktop/Code/Projects/cp-analyzer-recommender/app/api.py): Handles Codeforces REST API requests.
* [app/core/processor.py](file:///c:/Users/jeeta/OneDrive/Desktop/Code/Projects/cp-analyzer-recommender/app/core/processor.py): Processes submission arrays and maps problems.
* [app/core/analyzer.py](file:///c:/Users/jeeta/OneDrive/Desktop/Code/Projects/cp-analyzer-recommender/app/core/analyzer.py): Implements bucketing configs, mastery computations, and weak/unexplored classification.
* [app/core/recommender.py](file:///c:/Users/jeeta/OneDrive/Desktop/Code/Projects/cp-analyzer-recommender/app/core/recommender.py): Recommends unsolved problems.
* [scratch/test_pipeline.py](file:///c:/Users/jeeta/OneDrive/Desktop/Code/Projects/cp-analyzer-recommender/scratch/test_pipeline.py): Verification tests for the analyzer and recommender rules.
