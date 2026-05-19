# math_server.py
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("Math")


@mcp.tool()
def add(num1: int, num2: int) -> int:
    """Add two numbers. Use this tool when the user asks for addition only, not full expression evaluation."""
    return num1 + num2


@mcp.tool()
def multiply(num1: int, num2: int) -> int:
    """Multiply two numbers. Use this tool when the user asks for multiplication only, not full expression evaluation."""
    return num1 * num2


if __name__ == "__main__":
    mcp.run(transport="stdio")
