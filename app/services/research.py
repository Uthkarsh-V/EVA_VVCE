"""Research Helper: arXiv Search + Summarization + IEEE/ACM/Springer LNCS Templates."""

import xml.etree.ElementTree as ET
import httpx


OFFLINE_ARXIV_FALLBACK = [
    {
        "id": "1706.03762",
        "title": "Attention Is All You Need",
        "authors": ["Ashish Vaswani", "Noam Shazeer", "Niki Parmar"],
        "published": "2017-06-12",
        "summary": "Introduces the Transformer architecture based solely on self-attention mechanisms, replacing recurrence and convolutions for sequence transduction.",
        "link": "https://arxiv.org/abs/1706.03762",
        "source": "offline_curated_fallback",
    },
    {
        "id": "2005.11401",
        "title": "Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks",
        "authors": ["Patrick Lewis", "Ethan Perez", "Aleksandra Piktus"],
        "published": "2020-05-22",
        "summary": "Combines pre-trained parametric sequence-to-sequence models with non-parametric dense retrieval over external knowledge indices for grounded generation with provenance.",
        "link": "https://arxiv.org/abs/2005.11401",
        "source": "offline_curated_fallback",
    },
    {
        "id": "2401.15884",
        "title": "Corrective Retrieval Augmented Generation (CRAG)",
        "authors": ["Shi-Qi Yan", "Jia-Chen Gu", "Yun Zhu"],
        "published": "2024-01-29",
        "summary": "Evaluates retrieved document relevance and applies corrective filtering before synthesis to prevent hallucinated or off-scope context injection.",
        "link": "https://arxiv.org/abs/2401.15884",
        "source": "offline_curated_fallback",
    },
]

CONFERENCE_TEMPLATES: dict[str, dict[str, str]] = {
    "ieee": {
        "name": "IEEE Conference Two-Column LaTeX Template",
        "filename": "eva_ieee_conference.tex",
        "content": r"""\documentclass[conference]{IEEEtran}
\usepackage{cite,amsmath,amssymb,graphicx,hyperref}

\begin{document}
\title{E.V.A: Retrieval-Layer RBAC for Educational Virtual Assistants}

\author{
\IEEEauthorblockN{Aashsish A Shirahatti, Chandan Gowda H N, Uthkarsh Gowda V}
\IEEEauthorblockA{Dept. of CSE (AI \& ML), Vidyavardhaka College of Engineering, Mysuru, India\\
Guided by: Prof. Seema H R}
}
\maketitle

\begin{abstract}
Campus virtual assistants often enforce role checks post-retrieval, leaving cross-tier prompt-injection paths open. We present E.V.A, enforcing namespace isolation strictly at the retrieval layer alongside scripted SQL tools and hybrid BM25+Vector RAG.
\end{abstract}

\begin{IEEEkeywords}
RBAC, Retrieval-Augmented Generation, Campus ERP, Intent Classification
\end{IEEEkeywords}

\section{Introduction}
% Introduce the problem and architectural gap.
\section{System Architecture}
% Detail the Trust Boundary: RBAC Gate -> Classifier -> Router -> Audit Log.
\section{Experimental Evaluation}
% Report adversarial RBAC isolation accuracy and response latency.
\end{document}
""",
    },
    "acm": {
        "name": "ACM SIGCONF LaTeX Template",
        "filename": "eva_acm_sigconf.tex",
        "content": r"""\documentclass[sigconf]{acmart}
\title{E.V.A: Role-Isolated Campus Intelligence and Conversational OBE Surveys}
\author{Uthkarsh Gowda V}
\affiliation{\institution{Vidyavardhaka College of Engineering}\city{Mysuru}\country{India}}
\author{Aashsish A Shirahatti}
\affiliation{\institution{Vidyavardhaka College of Engineering}\city{Mysuru}\country{India}}
\author{Chandan Gowda H N}
\affiliation{\institution{Vidyavardhaka College of Engineering}\city{Mysuru}\country{India}}

\begin{document}
\begin{abstract}
We propose E.V.A, unifying structured campus operations, cited policy Q\&A, and conversational faculty feedback surveys under retrieval-layer RBAC.
\end{abstract}
\maketitle

\section{Introduction}
\section{Retrieval-Layer RBAC Gate}
\section{Conclusion}
\end{document}
""",
    },
    "springer_lncs": {
        "name": "Springer LNCS Conference LaTeX Template",
        "filename": "eva_springer_lncs.tex",
        "content": r"""\documentclass[runningheads]{llncs}
\usepackage{graphicx}
\begin{document}
\title{E.V.A: Educational Virtual Assistant with Namespace-Gated Hybrid RAG}
\author{Aashsish A Shirahatti \and Chandan Gowda H N \and Uthkarsh Gowda V}
\institute{Department of CSE (AI \& ML), Vidyavardhaka College of Engineering, Mysuru, India}
\maketitle

\begin{abstract}
This paper presents E.V.A, an engineering-led campus assistant separating Student, Staff, Management, and Parent tiers at the retrieval boundary.
\keywords{Campus AI \and RBAC \and Hybrid RAG \and OBE Attainment}
\end{abstract}

\section{Introduction}
\section{Methodology}
\section{Results and Discussion}
\end{document}
""",
    },
}


def search_arxiv(query: str, max_results: int = 5) -> dict:
    """Search arXiv Atom feed and return structured summaries."""
    url = "https://export.arxiv.org/api/query"
    params = {"search_query": f"all:{query}", "start": 0, "max_results": max_results}
    try:
        resp = httpx.get(url, params=params, timeout=8.0)
        if resp.status_code == 200:
            root = ET.fromstring(resp.text)
            ns = {"atom": "http://www.w3.org/2005/Atom"}
            papers = []
            for entry in root.findall("atom:entry", ns):
                title = (entry.findtext("atom:title", "", ns) or "").strip().replace("\n", " ")
                summary = (entry.findtext("atom:summary", "", ns) or "").strip().replace("\n", " ")
                published = (entry.findtext("atom:published", "", ns) or "")[:10]
                link = (entry.findtext("atom:id", "", ns) or "").strip()
                authors = [
                    (a.findtext("atom:name", "", ns) or "").strip()
                    for a in entry.findall("atom:author", ns)
                ]
                papers.append({
                    "id": link.split("/")[-1],
                    "title": title,
                    "authors": authors[:4],
                    "published": published,
                    "summary": summary[:450] + ("..." if len(summary) > 450 else ""),
                    "link": link,
                    "source": "arxiv_live",
                })
            if papers:
                return {"query": query, "mode": "live_arxiv", "papers": papers}
    except Exception:
        pass

    q_low = query.lower()
    matched = [
        p
        for p in OFFLINE_ARXIV_FALLBACK
        if any(w in (p["title"] + " " + p["summary"]).lower() for w in q_low.split())
    ]
    return {
        "query": query,
        "mode": "offline_fallback",
        "papers": matched or OFFLINE_ARXIV_FALLBACK,
    }


def get_conference_templates() -> dict[str, dict[str, str]]:
    return CONFERENCE_TEMPLATES
