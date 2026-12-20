# Relay MCP

Relay MCP is a Python command-line assistant for learning how an AI agent
uses the Model Context Protocol (MCP) to discover and call tools.

**Available today** — Chat with a Groq-hosted model from your terminal.
Relay remembers earlier turns and can call built-in tools to count words
and read the current UTC time. An independent MCP client can also use
Relay's Wikipedia research server. Connecting that server to Relay chat
and adding interactive approval prompts are planned for later phases.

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
Groq when you ask a question. Tool calls and results are included in that
context.

To try the built-in tools, ask:

```text
You: Use the word-count tool to count the words in "Relay can call local tools".
You: Use the UTC time tool to tell me the current time.
```

Each tool must be explicitly approved in the code before its handler can
run. Relay allows up to four rounds of tool use and eight tool calls per
user turn.

## Try the Wikipedia research server

From the project root, configure your MCP client to launch the server
with `python -m app.mcp.servers.research_server` using the Python
environment where Relay is installed. The server communicates over
standard input and output. It needs internet access to Wikipedia and runs
without a Groq API key.

The server exposes `search_wikipedia`. Pass a `query` and an optional
`limit` from 1 to 20 (default 5). The result contains a `results` list
with a title, plain-text snippet and article URL for each match.

You can also run the independent client test, which simulates Wikipedia's
HTTP responses and uses a real MCP subprocess connection.

```bash
python -m unittest discover -s tests/integration -v
```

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
