"""ACE TeamUp AI Agent.

A self-contained module that adds a Gemini-powered assistant to the existing backend.
Core idea: the LLM thinks and talks; code does the math, the search and the app actions.

Layout (framework-independent core first, FastAPI-specific files last):
    config.py              settings (env vars / .env)
    errors.py, models.py   shared exceptions and data classes
    instructions.py        the agent's system instruction
    llm_client.py          Gemini (google-genai) adapter + provider-neutral interface
    tool_registry.py       tool specs, argument validation, parallel safe execution, cache
    loop_controller.py     bounded tool-calling loop (max 5 LLM steps)
    response_formatter.py  RESULT / REASONING / DATA USED / CAVEAT + number verification
    fallback.py            rule-based mode when Gemini is unavailable
    actions.py             write actions: prepare -> confirm (UI button) -> execute -> undo
    orchestrator.py        ties everything together for one chat request (streams events)
    tools/                 one module per application feature
    security/              sanitising, confirmation store, rate limit, audit
    voice/                 spoken summaries and the voice-engine contract
    knowledge/             app documentation and keyword retrieval
    backend.py, router.py  the only files that import FastAPI / psycopg / existing app code
"""
