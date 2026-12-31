"""Run a failed order locally without a model, credentials or external requests."""

from verdikt import trace_agent, trace_tool


@trace_tool(name="lookup")
def lookup(item: str) -> int:
    catalogue = {"pine": 12}
    if item not in catalogue:
        raise LookupError("Missing catalogue entry")
    return catalogue[item]


@trace_tool(name="submit")
def submit(item: str) -> int:
    return lookup(item) * 2


@trace_agent(project="catalogue-agent")
def order() -> int:
    return submit("maple")


if __name__ == "__main__":
    try:
        order()
    except LookupError:
        print("Expected lookup failure. Open verdikt-trace.json in Verdikt.")
