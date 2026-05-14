"""CLI entry: `python -m agent run T-1001`."""
import argparse
import json
import sys

from agent.runtime import require_api_key, run


def _format(result) -> str:
    out = {
        "brief": result.brief.model_dump(),
        "telemetry": {
            "model": result.model,
            "turns": result.turns,
            "latency_ms": result.latency_ms,
            "cost_usd": result.cost_usd,
            "input_tokens": result.input_tokens,
            "output_tokens": result.output_tokens,
            "cache_read_tokens": result.cache_read_tokens,
            "cache_creation_tokens": result.cache_creation_tokens,
            "cache_read_ratio": result.cache_read_ratio,
        },
    }
    return json.dumps(out, indent=2)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="agent")
    sub = parser.add_subparsers(dest="cmd", required=True)
    run_p = sub.add_parser("run", help="Generate a handoff brief for one ticket id.")
    run_p.add_argument("ticket_id")
    run_p.add_argument(
        "--model",
        default="claude-sonnet-4-6",
        choices=["claude-haiku-4-5", "claude-sonnet-4-6", "claude-opus-4-7"],
        help="Claude model id to use for the agent loop.",
    )
    run_p.add_argument(
        "--prompt",
        default=None,
        help="Path to a system prompt file (for ablation runs). Defaults to agent/prompts/system.md.",
    )
    run_p.add_argument(
        "--no-cache",
        action="store_true",
        help="Disable prompt-cache control on the system block (for ablation).",
    )
    args = parser.parse_args(argv)

    if args.cmd == "run":
        require_api_key()
        from pathlib import Path
        from agent.runtime import DEFAULT_SYSTEM_PROMPT_PATH

        prompt_path = Path(args.prompt) if args.prompt else DEFAULT_SYSTEM_PROMPT_PATH
        result = run(
            args.ticket_id,
            model=args.model,
            prompt_path=prompt_path,
            disable_cache=args.no_cache,
        )
        print(_format(result))
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
