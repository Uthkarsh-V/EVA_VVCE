"""Labelled LLM fallback helper (Groq / OpenAI optional, built-in offline synthesizer default)."""

import httpx

from app.config import get_settings

settings = get_settings()

FALLBACK_BANNER = "⚠️ **[AI-Generated Fallback — Not Official VVCE Policy/Record]**\n\n"

OFFLINE_CONCEPT_KB: dict[str, str] = {
    "backpropagation": (
        "**Backpropagation** is the chain-rule algorithm used to train neural networks. "
        "1) **Forward pass**: compute activations layer by layer and evaluate loss $L$. "
        "2) **Backward pass**: compute gradients $\\partial L / \\partial W$ from output to input using the chain rule. "
        "3) **Parameter update**: update weights via $W \\leftarrow W - \\eta \\nabla_W L$."
    ),
    "gradient descent": (
        "**Gradient Descent** iteratively minimizes a loss function $J(\\theta)$ by stepping opposite to its gradient: "
        "$\\theta_{t+1} = \\theta_t - \\eta \\nabla J(\\theta_t)$. Variants include Batch GD, Stochastic GD (SGD), and Adam."
    ),
    "cnn": (
        "**Convolutional Neural Networks (CNNs)** extract spatial hierarchies using learnable convolutional kernels, "
        "non-linear activations (ReLU), pooling layers for translation invariance, and fully connected heads for classification."
    ),
    "rnn": (
        "**Recurrent Neural Networks (RNNs)** process sequential data by passing a hidden state $h_t = \\tanh(W_{hh}h_{t-1} + W_{xh}x_t)$ across time steps; "
        "LSTM and GRU cells add gating to mitigate vanishing gradients."
    ),
    "attention": (
        "**Scaled Dot-Product Attention** computes context-weighted representations: "
        "$\\text{Attention}(Q,K,V) = \\text{softmax}\\left(\\frac{QK^T}{\\sqrt{d_k}}\\right)V$, "
        "allowing Transformers to model long-range dependencies in parallel."
    ),
    "k means": (
        "**K-Means Clustering** partitions data into $k$ clusters by alternating between assigning points to the nearest centroid "
        "and updating each centroid to the mean of its assigned points until convergence."
    ),
}


def generate_labelled_fallback(query: str, role: str) -> str:
    """
    Answer general academic/conceptual doubts cleanly.
    Uses Groq or OpenAI if keys are configured, otherwise uses the deterministic offline study helper.
    Always prepends the explicit AI-Generated Fallback label required by E.V.A's design.
    """
    system_prompt = (
        "You are E.V.A's academic doubt-solving assistant for CSE (AI & ML) students at VVCE. "
        "Answer clearly and concisely. Never invent college dates, fees, or policies."
    )

    if settings.groq_api_key:
        try:
            resp = httpx.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {settings.groq_api_key}"},
                json={
                    "model": settings.groq_model,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": query},
                    ],
                    "temperature": 0.3,
                    "max_tokens": 500,
                },
                timeout=12.0,
            )
            if resp.status_code == 200:
                text = resp.json()["choices"][0]["message"]["content"].strip()
                return FALLBACK_BANNER + text
        except Exception:
            pass

    if settings.openai_api_key:
        try:
            resp = httpx.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {settings.openai_api_key}"},
                json={
                    "model": settings.openai_model,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": query},
                    ],
                    "temperature": 0.3,
                    "max_tokens": 500,
                },
                timeout=12.0,
            )
            if resp.status_code == 200:
                text = resp.json()["choices"][0]["message"]["content"].strip()
                return FALLBACK_BANNER + text
        except Exception:
            pass

    q_low = query.lower()
    for key, explanation in OFFLINE_CONCEPT_KB.items():
        if key in q_low:
            return FALLBACK_BANNER + explanation

    return (
        FALLBACK_BANNER
        + f"As a **{role}** study-helper response for _\"{query}\"_: break the problem into definitions, core equations/algorithm steps, "
        "and a worked example from your VTU AIML syllabus. (Connect a `GROQ_API_KEY` or `OPENAI_API_KEY` in `.env` for live generative responses, "
        "or ask about official VVCE timetables, fees, marks, notices, or handbook rules for verified SQL/RAG answers.)"
    )
