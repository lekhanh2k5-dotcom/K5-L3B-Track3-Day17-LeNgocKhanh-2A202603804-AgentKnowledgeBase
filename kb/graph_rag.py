"""Part 6 — GraphRAG: answer by walking the knowledge graph, not by ranking chunks.

    seeds     entities/symbols named in the question  +  pages BM25 likes best
    expand    breadth-first walk up to `hops`, skipping structural edges and hub nodes
    textualize  typed facts  "head -[REL]-> tail  (source; evidence)"  + best chunk per reached page

Global/community summaries (Edge et al., 2024) are a stretch goal; this is the *local* variant.

    python -m kb.graph_rag "Can I use the 3D view together with map mode?"
    python -m kb.graph_rag --related "map mode"
"""
from __future__ import annotations

import argparse
import re
from collections import Counter, deque
from itertools import chain
from functools import lru_cache

from . import llm
from .flat_rag import generate
from .graph_build import canon, load
from .retriever import get_retriever, tokenize

SKIP_RELATIONS = {"IN_SECTION", "NEXT", "MEMBER_OF"}   # structural: they connect everything to everything
HUB_DEGREE = 40                                        # do not expand *through* nodes busier than this
MAX_FACTS = 40
MAX_PAGES = 6


@lru_cache(maxsize=1)
def graph():
    return load()


def _label(g, n: str) -> str:
    return g.nodes[n].get("label", n)


# --------------------------------------------------------------------------- seeds
def seeds(question: str, g=None, k_pages: int = 3) -> list[str]:
    """Return seed node ids for the question, most specific first, no duplicates:
      1. every Symbol / Entity node whose canonical label occurs in the question
         (match whole words; for single-word labels require length >= 4 to avoid noise),
      2. the pages of the top-`k_pages` BM25 chunks for the question ("page:<slug>").
    """
    g = g or graph()
    q = re.sub(r"\s+", " ", re.sub(r"[`'\"]", "", question)).lower()

    cands = []
    for n, d in g.nodes(data=True):
        if not n.startswith(("sym:", "ent:")):
            continue
        key = canon(d.get("label", ""))
        if not key or (" " not in key and len(key) < 4):
            continue
        cands.append((len(key), n, key))
    cands.sort(key=lambda x: (-x[0], x[1]))          # dài trước

    taken, out = [], []
    for _, n, key in cands:
        spans = [m.span() for m in re.finditer(rf"(?<![\w.]){re.escape(key)}(?!\w|\.\w)", q)]
        # giữ nếu có ít nhất 1 lần xuất hiện không bị nhãn dài hơn bao trọn
        # (cùng span thì vẫn giữ: hai node khác nhau trùng canon label)
        free = [s for s in spans
                if not any(a <= s[0] and s[1] <= b and (a, b) != s for a, b in taken)]
        if free:
            out.append(n)
            taken.extend(free)

    for c in get_retriever().search(question, k_pages):
        pid = f"page:{c['slug']}"
        if pid in g:
            out.append(pid)
    return list(dict.fromkeys(out))                  # bỏ trùng, giữ thứ tự


# --------------------------------------------------------------------------- expand
def expand(g, start: list[str], hops: int = 2) -> tuple[set[str], list[tuple]]:
    """Breadth-first walk from the seeds over edges in BOTH directions, up to `hops` steps.
    Ignore SKIP_RELATIONS; hubs (degree > HUB_DEGREE) are reached but not expanded
    (seeds are always expanded). Returns (visited nodes, traversed edges, each once)."""
    start = [s for s in start if s in g]
    seed_set = set(start)
    visited = set(start)
    edges, seen = [], set()
    queue = deque((s, 0) for s in start)
    while queue:
        n, depth = queue.popleft()
        if depth >= hops:
            continue
        if n not in seed_set and g.degree(n) > HUB_DEGREE:
            continue
        for u, v, d in chain(g.out_edges(n, data=True), g.in_edges(n, data=True)):
            if d.get("relation") in SKIP_RELATIONS:
                continue
            if id(d) not in seen:                    # MultiDiGraph: mỗi edge 1 dict riêng
                seen.add(id(d))
                edges.append((u, v, d))
            other = v if u == n else u
            if other not in visited:
                visited.add(other)
                queue.append((other, depth + 1))
    return visited, edges


# --------------------------------------------------------------------------- textualize
FACT_RELATIONS = {"RELATED", "LINKS_TO", "MENTIONS"}


def _edge_score(d: dict, question_tokens: set[str], g, u, v) -> float:
    """Prefer semantic (llm) edges and edges whose endpoints share words with the question."""
    words = set(tokenize(_label(g, u) + " " + _label(g, v)))
    return {"llm": 3.0, "derived": 1.0}.get(d.get("layer"), 0.5) + len(words & question_tokens)


def textualize(g, question: str, nodes: set[str], edges: list[tuple]) -> tuple[str, list[str]]:
    """Turn the subgraph into LLM context. Returns (context text, page slugs used)."""
    qt = set(tokenize(question))

    # --- facts: llm edges + RELATED/LINKS_TO/MENTIONS, xếp theo _edge_score
    kept = [(u, v, d) for u, v, d in edges
            if d.get("layer") == "llm" or d.get("relation") in FACT_RELATIONS]
    kept.sort(key=lambda e: (-_edge_score(e[2], qt, g, e[0], e[1]), e[0], e[1]))
    kept = kept[:MAX_FACTS]

    facts, cites = [], Counter()
    for u, v, d in kept:
        src = d.get("source", "")
        is_page = bool(src) and f"page:{src}" in g    # chỉ slug thật mới được cite
        line = f"{_label(g, u)} -[{d.get('relation', '?')}]-> {_label(g, v)}"
        if is_page:
            line += f"   [{src}]"
            cites[src] += 1
        if d.get("layer") == "llm" and d.get("evidence"):
            line += f' "{d["evidence"][:200]}"'
        facts.append(line)

    # --- passages: trang được cite nhiều nhất, mỗi trang 1 chunk BM25 tốt nhất
    reached = sorted((n[len("page:"):] for n in nodes if n.startswith("page:")),
                     key=lambda s: (-cites[s], s))[:MAX_PAGES]
    r = get_retriever()
    scores = r.bm25.scores(tokenize(question))       # chấm 1 lần cho mọi chunk
    best: dict[str, int] = {}
    for i, c in enumerate(r.chunks):
        s = c["slug"]
        if s in reached and (s not in best or scores[i] > scores[best[s]]):
            best[s] = i

    pages = [s for s in reached if s in best]
    passages = [f"[{s}] {r.chunks[best[s]]['text']}" for s in pages]

    parts = []
    if facts:
        parts.append("Facts from the knowledge graph:\n" + "\n".join(facts))
    if passages:
        parts.append("Passages:\n" + "\n\n".join(passages))
    return "\n\n".join(parts), pages


# --------------------------------------------------------------------------- answer
def answer(question: str, hops: int = 2, hybrid: bool = False) -> dict:
    """GraphRAG answer. hybrid=True also appends the flat-RAG top-4 chunks (graph + text)."""
    g = graph()
    start = seeds(question, g)
    nodes, edges = expand(g, start, hops)
    context, pages = textualize(g, question, nodes, edges)
    if hybrid:
        extra = [c for c in get_retriever().search(question, 4) if c["slug"] not in pages]
        context += "\n\n" + "\n\n".join(f"[{c['slug']}] {c['text']}" for c in extra)
        pages += list(dict.fromkeys(c["slug"] for c in extra))
    return {"answer": generate(question, context), "pages": pages, "seeds": start[:10],
            "subgraph": {"nodes": len(nodes), "edges": len(edges)},
            "context_tokens": llm.approx_tokens(context)}


def related(entity: str, g=None) -> list[str]:
    """Every semantic (llm-layer) edge touching an entity, for exploration in class."""
    g = g or graph()
    key = canon(entity)
    nodes = [n for n, d in g.nodes(data=True) if canon(d.get("label", "")) == key]
    out = []
    for n in nodes:
        for u, v, d in list(g.out_edges(n, data=True)) + list(g.in_edges(n, data=True)):
            if d.get("layer") == "llm":
                out.append(f"{_label(g, u)} -[{d['relation']}]-> {_label(g, v)}  [{d['source']}]")
    return sorted(set(out))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("question", nargs="*")
    ap.add_argument("--related")
    ap.add_argument("--hybrid", action="store_true")
    args = ap.parse_args()
    if args.related:
        print("\n".join(related(args.related)) or "(no semantic edges: did you build with the LLM layer?)")
    else:
        q = " ".join(args.question) or "Can I use the 3D view together with map mode?"
        out = answer(q, hybrid=args.hybrid)
        print(out["answer"], "\n\npages:", ", ".join(out["pages"]))
        print("seeds:", out["seeds"], "| subgraph:", out["subgraph"])
