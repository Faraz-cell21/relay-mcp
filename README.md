# Relay MCP

Relay MCP is a Python command-line assistant for learning how an AI agent
uses the Model Context Protocol (MCP) to discover and call tools.

**Available today** — Chat with a Groq-hosted model from your terminal.
Relay remembers earlier turns and can call built-in tools to count words
and read the current UTC time. Chat also discovers tools from configured
MCP servers. Relay can search Wikipedia and save a report after you
approve the write.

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
and discovers tools once at startup. The default configuration starts
the Wikipedia research and filesystem servers.

Add trusted stdio servers to the `servers` array, or select another file
with `relay-mcp chat --mcp-config path/to/servers.json`. Each entry has a
unique `name`, a `command`, and optional `args`, `approved`, and
`ask_by_default` fields.
Use `{python}` as the command to launch a Python server with the same
interpreter as Relay. Relative paths use the directory you launch Relay from.
An empty `servers` array starts a chat with only built-in tools.

Relay starts every configured server for discovery. Only configure
commands you trust to run locally. Set `"approved": true` to let chat
invoke tools from that server. The default is `false`.

### Approval rules

Relay reads `configs/approval_policies.yaml`. A rule maps an exact tool name
to `allow`, `ask`, or `deny`. For servers approved for tool use, the
matching rule takes precedence over the server default. Without a matching
rule, approved tools run automatically unless their server sets
`"ask_by_default": true`. Use `relay-mcp chat --approval-policies path/to/rules.yaml`
to choose a different policy file.

An `ask` rule shows the tool name and its validated arguments in an
interactive terminal. Type `y` or `yes` to approve that call. Enter, any
other answer, or end of input declines it. Piped chat also declines calls
that need approval.

### Save a research report

From the project root, create the configured output directory and start
chat in a terminal.

~~~bash
mkdir -p .relay/reports
relay-mcp chat
~~~

~~~text
You: Research PostgreSQL and MongoDB indexing on Wikipedia and save a Markdown summary as indexing.md.
~~~

Review the proposed path and content before responding to the confirmation
prompt. Relative paths are based on `.relay/reports`. The filesystem server
can create or replace UTF-8 files in that directory and its existing
subdirectories. It rejects absolute paths, parent traversal, and symlinks
inside the directory. Change the `--root` argument in the server config to
use a different output directory.

### Add the external Time MCP server

Install the optional dependency and select the configuration that runs
the upstream server alongside research and filesystem.
[Time MCP Server documentation](https://github.com/modelcontextprotocol/servers/tree/main/src/time)

~~~bash
python -m pip install -e '.[time-server]'
relay-mcp chat --mcp-config configs/mcp_servers_with_time.json
~~~

Try asking for the current time in `Asia/Karachi`. The bundled policy
allows `mcp_time_get_current_time` and denies `mcp_time_convert_time`.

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
