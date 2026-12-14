"""Searches PubMed for meta-analyses about a pair of variables.

Uses NCBI's free E-utilities API in two steps: esearch turns a query into a
list of paper IDs (PMIDs), then efetch returns each paper's title and abstract.
"""

import logging
import threading
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass

import requests

from decision_process.config import NCBI_API_KEY
from decision_process.errors import PubMedUnavailable
from models.app_info import APP_NAME
from models.domain_search import (
    PUBMED_EUTILS_URL,
    PUBMED_INTERVAL_SECONDS,
    PUBMED_INTERVAL_WITH_KEY_SECONDS,
    PUBMED_MAX_RETRIES,
    PUBMED_TIMEOUT_SECONDS,
)

logger = logging.getLogger(__name__)

# Pairs are searched in parallel, so every request waits its turn here to
# stay under PubMed's rate limit
_MIN_INTERVAL = (
    PUBMED_INTERVAL_WITH_KEY_SECONDS if NCBI_API_KEY else PUBMED_INTERVAL_SECONDS
)
_rate_lock = threading.Lock()
_last_request = 0.0


@dataclass
class Article:
    """One PubMed paper. Only the abstract is sent to the LLM."""

    pmid: str
    title: str
    abstract: str


def search_meta_analyses(var_a: str, var_b: str, max_results: int = 10) -> list[Article]:
    """Meta-analyses that mention both variables, most relevant first.

    Returns an empty list when PubMed finds nothing. Raises PubMedUnavailable
    if PubMed can't be reached or its answer can't be read.
    """
    # Papers naming both variables in the title are the most on-topic, but
    # there are often only a few. Fill the remaining slots with papers that
    # name both in the title or abstract (these include broad umbrella
    # reviews that list many risk factors, so they come second).
    # Without field tags PubMed expands terms so widely that off-topic
    # papers come back. [pt] = publication type, so only meta-analyses.
    logger.info(
        "%s ↔ %s: searching PubMed for meta-analyses with both in the title...",
        var_a, var_b,
    )
    title_ids = _search_ids(_pair_query(var_a, var_b, "ti"), max_results)
    logger.info(
        "%s ↔ %s: %d found by title. Searching titles and abstracts for more...",
        var_a, var_b, len(title_ids),
    )
    abstract_ids = _search_ids(_pair_query(var_a, var_b, "tiab"), max_results)
    pmids = list(dict.fromkeys(title_ids + abstract_ids))[:max_results]
    if not pmids:
        return []
    logger.info(
        "%s ↔ %s: %d meta-analyses selected. Downloading their abstracts...",
        var_a, var_b, len(pmids),
    )
    return _fetch_articles(pmids)


def _pair_query(var_a: str, var_b: str, field: str) -> str:
    return f"({var_a}[{field}]) AND ({var_b}[{field}]) AND meta-analysis[pt]"


def _base_params() -> dict:
    params = {"db": "pubmed", "tool": APP_NAME}
    # A key raises PubMed's rate limit from 3 to 10 requests per second
    if NCBI_API_KEY:
        params["api_key"] = NCBI_API_KEY
    return params


def _get(endpoint: str, params: dict) -> requests.Response:
    """GET an E-utilities endpoint, spacing requests to stay under the rate limit.

    Temporary failures (too many requests, server errors, timeouts, lost
    connection) are retried after a short wait. Raises PubMedUnavailable if
    the request still fails.
    """
    global _last_request
    for attempt in range(PUBMED_MAX_RETRIES + 1):
        with _rate_lock:
            wait = _last_request + _MIN_INTERVAL - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            _last_request = time.monotonic()

        last_try = attempt == PUBMED_MAX_RETRIES
        try:
            response = requests.get(
                f"{PUBMED_EUTILS_URL}/{endpoint}",
                params=params,
                timeout=PUBMED_TIMEOUT_SECONDS,
            )
        except requests.RequestException as e:  # timeout, no internet, DNS, ...
            if last_try:
                raise PubMedUnavailable(
                    "Couldn't reach PubMed. Check your internet connection."
                ) from e
            problem = f"couldn't connect ({type(e).__name__})"
        else:
            if response.ok:
                return response
            temporary = response.status_code == 429 or response.status_code >= 500
            if not temporary or last_try:
                raise PubMedUnavailable(
                    f"PubMed returned an error (HTTP {response.status_code}). "
                    "Try again in a few minutes."
                )
            problem = f"HTTP {response.status_code}"
        wait = 1 + attempt  # 1s, 2s, 3s
        logger.warning(
            "PubMed: %s, retrying in %d s (retry %d of %d).",
            problem, wait, attempt + 1, PUBMED_MAX_RETRIES,
        )
        time.sleep(wait)
    raise AssertionError("unreachable")


def _search_ids(query: str, max_results: int) -> list[str]:
    params = _base_params() | {
        "term": query,
        "retmax": max_results,
        "sort": "relevance",
        "retmode": "json",
    }
    response = _get("esearch.fcgi", params)
    try:
        return response.json()["esearchresult"]["idlist"]
    except (ValueError, KeyError, TypeError) as e:
        raise PubMedUnavailable("PubMed returned an unreadable search result.") from e


def _fetch_articles(pmids: list[str]) -> list[Article]:
    params = _base_params() | {"id": ",".join(pmids), "retmode": "xml"}
    response = _get("efetch.fcgi", params)

    try:
        root = ET.fromstring(response.content)
    except ET.ParseError as e:
        raise PubMedUnavailable("PubMed returned unreadable article data.") from e
    articles = [_parse_article(node) for node in root.iter("PubmedArticle")]
    # efetch doesn't promise to keep our order, so restore relevance order
    articles.sort(key=lambda a: pmids.index(a.pmid) if a.pmid in pmids else len(pmids))
    return articles


def _parse_article(node: ET.Element) -> Article:
    pmid = node.findtext(".//PMID", default="")

    # itertext() keeps text inside formatting tags like <i> or <sup>
    title_node = node.find(".//ArticleTitle")
    title = "".join(title_node.itertext()).strip() if title_node is not None else ""

    # Structured abstracts are split into labeled parts (BACKGROUND, METHODS, ...)
    parts = []
    for section in node.findall(".//Abstract/AbstractText"):
        text = "".join(section.itertext()).strip()
        label = section.get("Label")
        parts.append(f"{label}: {text}" if label else text)

    return Article(pmid=pmid, title=title, abstract="\n".join(parts))
