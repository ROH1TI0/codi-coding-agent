"""Keep complete tool-call/result groups inside a conservative local context budget."""

import json

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage


def token_estimate(messages):
    return sum(
        (len(str(m.content).encode()) + len(json.dumps(getattr(m, "tool_calls", [])).encode())) // 3 + 16
        for m in messages
    )


def bounded_context(system, messages, limit, output_reserve, scale=1.0):
    """Select recent tool-call groups that fit the context window.

    scale converts local estimates into provider tokens; run_agent calibrates it from reported usage.
    """
    # Tool schemas and wrapper overhead also occupy context. Estimates are conservative, not a billing cap.
    available = max(512, limit - output_reserve - 1500)

    def estimate(group):
        return int(token_estimate(group) * scale) + 1

    first = next(
        (m for m in messages if isinstance(m, HumanMessage)), HumanMessage(content="Continue the task.")
    )
    if estimate([SystemMessage(content=system), first]) > available - 256:
        raise ValueError(
            "Task exceeds the context budget; shorten the request or increase CODI_CONTEXT_TOKENS"
        )
    groups = []
    for message in messages:
        if isinstance(message, HumanMessage):
            continue
        if isinstance(message, AIMessage):
            groups.append([message])
        elif isinstance(message, ToolMessage) and groups:
            groups[-1].append(message)
    selected = []
    used = estimate([SystemMessage(content=system), first])
    shortened = False
    for group in reversed(groups):
        room = available - used
        if room < 150:
            shortened = True
            break
        tools = [m for m in group if isinstance(m, ToolMessage)]
        cap = max(
            120,
            (int(room * 3 / scale) - sum(len(str(m.content)) for m in group if not isinstance(m, ToolMessage)))
            // max(1, len(tools)),
        )
        clipped = [
            m.model_copy(
                update={
                    "content": str(m.content)[:cap]
                    + "\n[Context excerpt truncated; request a smaller line range if needed.]"
                }
            )
            if isinstance(m, ToolMessage) and len(str(m.content)) > cap
            else m
            for m in group
        ]
        size = estimate(clipped)
        if size + used > available:
            shortened = True
            break
        selected.insert(0, clipped)
        used += size
        shortened = shortened or clipped != group
    shortened = shortened or len(selected) < len(groups)
    notice = (
        "\nEarlier conversation/tool output was omitted to fit context. Re-inspect focused ranges when needed; never infer omitted test results."
        if shortened
        else ""
    )
    return [SystemMessage(content=system + notice), first, *[m for group in selected for m in group]], {
        "estimated_input_tokens": used + 1500,
        "context_trimmed": shortened,
    }
