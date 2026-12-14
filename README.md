# Causalitty

Causalitty is a desktop app for building a causal graph (CPDAG) from your own
domain knowledge, checking it against a dataset, and fixing it where the data
disagrees, all without writing code.

It sits between manual tools like [DAGitty](https://www.dagitty.net/), where
you draw every edge yourself, and fully automatic causal discovery, where an
algorithm decides everything for you.

## Features

- **Projects:** start a new project from a dataset (its columns become the
  graph's nodes) or open a saved `.causalitty` project. Graphs can also be
  imported from and exported to DAGitty model code.
- **Graph editor:** select, drag, and add or remove directed and undirected
  edges, much like DAGitty. Each variable has a data type and a role.
- **Domain Search:** pick some variables and the app searches PubMed for
  meta-analyses on every pair, then asks an LLM which edge the literature
  supports: directed, undirected or none. Suggestions are highlighted and you
  accept or reject them one by one. Only abstracts are sent to the LLM.
- **CI Tests:** the app lists every conditional independence the graph implies
  (d-separation) and tests each one against the dataset, one at a time or all
  at once. P-values are adjusted with Benjamini–Hochberg and each test shows a
  pass or fail.
- **GES Fix** *(in progress)*: patch the graph where CI tests fail with a
  Greedy Equivalence Search that starts from your graph and changes as little
  as possible. Its score is `S(G) = BIC(G | D) − γ · SHD(G, G_orig)`, where a
  higher γ keeps more of the original graph.

## Getting started

Requirements: Windows and Python 3.12 or later.

```powershell
git clone https://github.com/khalil212002/CausalDiscovery.git
cd CausalDiscovery
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### API keys

Domain Search needs a Google Gemini API key. Copy `.env.example` to `.env` at
the repo root and fill it in:

```
GEMINI_API_KEY=your-gemini-key
NCBI_API_KEY=            # optional, raises the PubMed rate limit
```

`.env` is ignored by git, so your keys never reach GitHub. The rest of the app
works without any keys.

### Run

```powershell
.venv\Scripts\python.exe src\main.py
```

## Project layout

```
src/
├── main.py             entry point: splash → start screen → main window
├── screens/            every window, dialog and dock (start screen, CI panel...)
├── graph_editor/       the graph editor widget (scene, nodes, arrows)
├── CPDAG/              graph model, project files, datasets, DAGitty, CI tests
├── decision_process/   Domain Search: PubMed client, LLM providers, prompts
├── immersion/          Domain Search UI: controller and suggestion boxes
├── project/            recent projects list
└── models/             shared settings: colors, types, names, sizes
```

External services sit behind their own interfaces
(`decision_process/llm_provider.py` for the LLM, `pubmed_client.py` for
PubMed), so another or a local LLM can be plugged in without touching the rest
of the app.

## Built with

[PySide6](https://doc.qt.io/qtforpython-6/) ·
[pgmpy](https://pgmpy.org/) ·
[NumPy](https://numpy.org/) ·
[pandas](https://pandas.pydata.org/) ·
[google-genai](https://github.com/googleapis/python-genai) ·
[QtAwesome](https://github.com/spyder-ide/qtawesome)
