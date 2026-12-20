# Relay MCP

Relay MCP is a Python command-line assistant for learning how an AI agent
uses the Model Context Protocol (MCP) to discover and call tools.

**Available today** — Chat with a Groq-hosted model from your terminal.
Relay remembers earlier turns and can call built-in tools to count words
and read the current UTC time. Chat also discovers tools from configured
MCP servers, including Relay's Wikipedia research server.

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

Relay allows up to four rounds of tool use and eight tool calls per
user turn.

## Use MCP tools from chat

From the project root, `relay-mcp chat` reads `configs/mcp_servers.json`
and discovers tools once at startup. The included configuration exposes
Wikipedia search as `mcp_research_search_wikipedia`. Try asking Relay to
search Wikipedia for an article on the Model Context Protocol.

Add trusted stdio servers to the `servers` array, or select another file
with `relay-mcp chat --mcp-config path/to/servers.json`. Each entry has a
unique `name`, a `command`, optional `args`, and optional `approved`.
Use `{python}` as the command to launch a Python server with the same
interpreter as Relay. Relative paths use the directory you launch Relay from.
An empty `servers` array starts a chat with only built-in tools.

Relay starts every configured server for discovery. Set `"approved": true`
to let chat invoke tools from that server. The default is `false`.

## Use the Wikipedia research server from another MCP client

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

A future version should be able to handle this request:

> Research PostgreSQL and MongoDB, compare their indexing features, and
> save the comparison to a Markdown file.

Relay would discover tools from research and filesystem servers, gather
the relevant information, draft the comparison, and ask for approval
before writing the file. It would then report where the file was saved
or explain which step failed.
