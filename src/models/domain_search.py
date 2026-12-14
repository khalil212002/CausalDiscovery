"""Settings of Domain Search: how papers are found on PubMed, which LLM reads
them, and how failures are retried. Change them here, not in the code that
uses them (src/decision_process).

API keys are not here: they are read from the .env file at the project root
(see decision_process/config.py).
"""

# --- Searching pairs ---------------------------------------------------------

# Meta-analyses fetched per pair. Many turn out not to study the pair, so
# fetch enough that some relevant ones remain after the LLM filters them out.
MAX_PAPERS_PER_PAIR: int = 12

# Pairs searched at the same time. Most of the time is spent waiting on
# PubMed and the LLM, so threads are enough. PubMed's rate limit is still
# respected, whatever this is set to.
MAX_PARALLEL_PAIRS: int = 4

# Times to ask the LLM about one pair when its answer can't be read
LLM_ATTEMPTS: int = 2

# --- PubMed ------------------------------------------------------------------

PUBMED_EUTILS_URL: str = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
# Link to one paper on the PubMed website, shown with its abstract
PUBMED_ARTICLE_URL: str = "https://pubmed.ncbi.nlm.nih.gov/{pmid}/"
PUBMED_TIMEOUT_SECONDS: float = 15

# Smallest gap between two PubMed requests. PubMed allows 3 requests per
# second without an NCBI_API_KEY, 10 with one; these stay a little under.
PUBMED_INTERVAL_SECONDS: float = 0.4
PUBMED_INTERVAL_WITH_KEY_SECONDS: float = 0.12

# Extra tries for a request PubMed refuses for a moment (429 too many
# requests, server error, lost connection). Waits 1 s, 2 s, 3 s, ...
PUBMED_MAX_RETRIES: int = 3

# --- LLM (Gemini) ------------------------------------------------------------

# Fast and cheap enough to run once per variable pair. For example,
# "gemini-3.5-flash-lite" is faster but may judge the papers less well.
GEMINI_MODEL: str = "gemini-3.5-flash"

# Extra tries for errors that may pass on their own (per-minute rate limit,
# server overloaded). Waits double from the base (5 s, 10 s, 20 s) unless
# Gemini says how long to wait, and never exceed the maximum: the per-minute
# limit resets within 60 seconds.
GEMINI_MAX_RETRIES: int = 3
GEMINI_RETRY_BASE_SECONDS: float = 5
GEMINI_MAX_WAIT_SECONDS: float = 60
