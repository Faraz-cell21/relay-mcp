# Relay MCP

Relay MCP is a Python command-line assistant for learning how an AI agent
uses the Model Context Protocol (MCP) to discover and call tools.

**Available today** — Chat with a Groq-hosted model from your terminal.
Relay remembers earlier messages during the current session. MCP server
connections, tool execution and approval prompts are still in development.

## Run locally

You need Python 3.10 or newer and a Groq API key for chat. From the
project root on Linux or macOS, create a virtual environment and install
the CLI in editable mode.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
```

Check your settings without making an API request.

```bash
relay-mcp
```

This prints the selected model and whether an API key is configured.
If you don't already have a `.env` file, copy the template.

```bash
cp -n .env.example .env
```

Set `GROQ_API_KEY` in `.env`. You can also set `GROQ_MODEL` to choose a
different model. If omitted, it defaults to `openai/gpt-oss-120b`.
Relay reads `.env` from the current directory. Shell variables take
precedence. Keep your API key out of version control.

Start a session and try a follow-up question.

```bash
relay-mcp chat
```

```text
You: What does an MCP server do?
You: Give me a Python example of the first capability you mentioned.
```

Type `/exit` or press Ctrl+D to quit. Each new session starts with an
empty chat history. Your messages and conversation context are sent to
Groq when you ask a question.

## End goal

Add a compatible MCP server through configuration and use its tools from
the same terminal session without changing the agent's Python code.

For example, a future version should be able to handle this request:

> Research PostgreSQL and MongoDB, compare their indexing features, and
> save the comparison to a Markdown file.

Relay would discover tools from research and filesystem servers, gather
the relevant information, draft the comparison, and ask for approval
before writing the file. It would then report where the file was saved
or explain which step failed.
