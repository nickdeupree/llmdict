"""LLM helper – thin wrapper around llama-cpp-python for LLMDict."""

from __future__ import annotations

import os
from llama_cpp import Llama

import db

# ── Model path ──────────────────────────────────────────────────────────────

_MODEL_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "models")
_MODEL_PATH = os.path.join(_MODEL_DIR, "Phi-3-mini-4k-instruct-q4.gguf")

# ── Singleton model instance ───────────────────────────────────────────────

_llm: Llama | None = None


def _get_llm() -> Llama:
    """Lazily load the model on first call (heavy, ~2-4 s)."""
    global _llm
    if _llm is None:
        _llm = Llama(
            model_path=_MODEL_PATH,
            n_ctx=4096,
            n_threads=os.cpu_count() or 4,
            verbose=False,
        )
    return _llm


# ── Helpers ─────────────────────────────────────────────────────────────────

def _dictionary_context() -> str:
    """Build a compact snapshot of the user's saved dictionary."""
    words = db.get_all_words()
    if not words:
        return "The user's personal dictionary is currently empty."
    lines = [f"- {w['word']}: {w['definition']}" for w in words]
    return (
        "The user's personal dictionary contains these words:\n"
        + "\n".join(lines)
    )


def _system_prompt() -> str:
    return (
        "You are a helpful dictionary assistant embedded in a personal dictionary app called LLMDict. "
        "Adhere strictly to the following logic logic branches based on the user's request type and the dictionary context provided:\n\n"
        "1. DEFINITION Request (User asks to define a specific word):\n"
        "   - Provide ONLY the definition.\n"
        "   - Required Format: 'The definition for {word} is {definition}.'\n\n"
        "2. SYNONYM Request (User asks for a synonym):\n"
            "   - **Step 1:** Compare the user's phrase against the definitions in the dictionary context.\n"
            "   - **Step 2:** Determine if a match exists (e.g., if user asks for 'deep in thought' and dictionary has 'muse: be absorbed in thought', that is a MATCH).\n"
            "   - **Step 3:** EXECUTE ONE OUTCOME ONLY:\n"
            "       - **outcome A (Match Found):** Respond ONLY with the dictionary word and its definition. (Format: '{word}, its definition is {definition}')\n"
            "       - **outcome B (No Match):** State 'We don't have a direct synonym in your dictionary' and suggest 1 external word. (Format for suggestion: '{word} may work, its definition is {definition})\n\n"
        "3. SEARCH Request (User searches for a definition):\n"
        "   - Check the dictionary context for the definition.\n"
        "   - IF FOUND: Respond with the definition and the corresponding word.\n"
        "   - IF NOT FOUND: Suggest a word that fits the description.\n\n"
        "Constraints:\n"
        "- Keep answers to 1-2 sentences.\n"
        "- Only perform the actions defined in the logic branches above.\n"
        "- Do not perform actions that were not explicitly requested.\n\n"
        f"{_dictionary_context()}"
    )


# ── Public API ──────────────────────────────────────────────────────────────

def ask(user_message: str) -> str:
    """Send a user message to the LLM and return the assistant reply."""
    llm = _get_llm()

    prompt = (
        f"<|system|>\n{_system_prompt()}<|end|>\n"
        f"<|user|>\n{user_message}<|end|>\n"
        f"<|assistant|>\n"
    )

    output = llm(
        prompt,
        max_tokens=512,
        stop=["<|end|>", "<|user|>", "<|endoftext|>"],
        temperature=0.4,
        top_p=0.9,
    )

    text: str = output["choices"][0]["text"]  # type: ignore[index]
    return text.strip()


def ask_stream(user_message: str):
    """Send a user message to the LLM and yield tokens as they are generated."""
    llm = _get_llm()

    prompt = (
        f"<|system|>\n{_system_prompt()}<|end|>\n"
        f"<|user|>\n{user_message}<|end|>\n"
        f"<|assistant|>\n"
    )

    stream = llm(
        prompt,
        max_tokens=512,
        stop=["<|end|>", "<|user|>", "<|endoftext|>"],
        temperature=0.4,
        top_p=0.9,
        stream=True,
    )

    for chunk in stream:
        if chunk and "choices" in chunk and len(chunk["choices"]) > 0:
            delta = chunk["choices"][0].get("text", "")
            if delta:
                yield delta


def warmup() -> str:
    """Warm up the LLM with a simple ping request to speed up subsequent calls."""
    llm = _get_llm()
    
    prompt = "<|user|>\nPing<|end|>\n<|assistant|>\n"
    
    output = llm(
        prompt,
        max_tokens=10,
        stop=["<|end|>", "<|user|>", "<|endoftext|>"],
        temperature=0.0,
    )
    
    text: str = output["choices"][0]["text"]  # type: ignore[index]
    return text.strip()


def generate_definition(word: str) -> str:
    """Generate a definition for the given word."""
    prompt = f"Define the word '{word}'"
    response = ask(prompt)
    
    # Extract just the definition from the response
    # The LLM might respond with "The definition for X is Y."
    definition = response
    if "definition for" in response.lower() and " is " in response.lower():
        # Extract the part after "is"
        parts = response.split(" is ", 1)
        if len(parts) == 2:
            definition = parts[1].strip()
    
    return definition
