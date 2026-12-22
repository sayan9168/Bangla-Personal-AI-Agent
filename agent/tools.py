from typing import List, Dict, Any, Callable
import datetime
import httpx


def get_current_datetime(_: str = "") -> str:
    now = datetime.datetime.now()
    return now.strftime("%Y-%m-%d %H:%M:%S %A")


def calculator(expression: str) -> str:
    """Safe basic calculator."""
    allowed = set("0123456789+-*/().% ")
    if not all(c in allowed for c in expression):
        return "Error: invalid characters"
    try:
        result = eval(expression, {"__builtins__": {}}, {})
        return str(result)
    except Exception as e:
        return f"Error: {e}"


def web_search(query: str) -> str:
    """Very basic search placeholder. Replace with real API later."""
    # TODO: integrate DuckDuckGo / Serper / Tavily
    return f"[Search placeholder] Results for: {query}. Integrate a real search API here."


TOOL_DEFINITIONS: List[Dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "get_current_datetime",
            "description": "Get current date and time",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "calculator",
            "description": "Evaluate a math expression",
            "parameters": {
                "type": "object",
                "properties": {
                    "expression": {"type": "string", "description": "Math expression"}
                },
                "required": ["expression"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "Search the web for information",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Search query"}
                },
                "required": ["query"],
            },
        },
    },
]

TOOL_MAP: Dict[str, Callable] = {
    "get_current_datetime": get_current_datetime,
    "calculator": calculator,
    "web_search": web_search,
}


def run_tool(name: str, arguments: Dict[str, Any]) -> str:
    fn = TOOL_MAP.get(name)
    if not fn:
        return f"Unknown tool: {name}"
    try:
        if name == "get_current_datetime":
            return fn()
        return fn(**arguments)
    except Exception as e:
        return f"Tool error: {e}"
