"""Load and evaluate per-tool approval rules."""

import re
from enum import Enum
from pathlib import Path

import yaml
from yaml.nodes import MappingNode, ScalarNode

from app.tools.schemas import Tool

DEFAULT_POLICIES = Path("configs/approval_policies.yaml")
TOOL_NAME = re.compile(r"[a-zA-Z0-9_-]{1,64}")


class ApprovalDecision(str, Enum):
    ALLOW = "allow"
    ASK = "ask"
    DENY = "deny"


class ApprovalPolicies:
    def __init__(self, rules: dict[str, ApprovalDecision] | None = None) -> None:
        self._rules = dict(rules or {})

    def decision_for(self, tool: Tool) -> ApprovalDecision:
        if not tool.approved:
            return ApprovalDecision.DENY
        fallback = ApprovalDecision.ASK if tool.ask_by_default else ApprovalDecision.ALLOW
        return self._rules.get(tool.name, fallback)


def load_approval_policies(path: Path | None = None) -> ApprovalPolicies:
    policy_path = DEFAULT_POLICIES if path is None else path
    try:
        raw = policy_path.read_text(encoding="utf-8")
    except FileNotFoundError as error:
        if path is None:
            return ApprovalPolicies()
        raise ValueError(f"Approval policy file not found: {policy_path}") from error
    except (OSError, UnicodeError) as error:
        raise ValueError(f"Could not read approval policies: {policy_path}") from error

    try:
        document = yaml.compose(raw, Loader=yaml.SafeLoader)
        if not isinstance(document, MappingNode):
            raise ValueError("Expected a mapping of tool names to approval decisions.")
        rules: dict[str, ApprovalDecision] = {}
        for name, decision in document.value:
            if (
                not isinstance(name, ScalarNode)
                or name.tag != "tag:yaml.org,2002:str"
                or not TOOL_NAME.fullmatch(name.value)
            ):
                raise ValueError("Expected a valid tool name.")
            if name.value in rules:
                raise ValueError(f"Duplicate rule for {name.value}.")
            if (
                not isinstance(decision, ScalarNode)
                or decision.tag != "tag:yaml.org,2002:str"
                or decision.value not in ("allow", "ask", "deny")
            ):
                raise ValueError(f"Rule for {name.value} must be allow, ask or deny.")
            rules[name.value] = ApprovalDecision(decision.value)
    except yaml.YAMLError as error:
        raise ValueError(f"Invalid YAML in approval policies: {policy_path}") from error
    except ValueError as error:
        raise ValueError(f"Invalid approval policies {policy_path}: {error}") from error

    return ApprovalPolicies(rules)
