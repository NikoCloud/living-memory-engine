"""
LME v0.2 — Command-line interface
"""

import argparse
import json
import os
import sys
import yaml
from pathlib import Path

import requests

DEFAULT_API = os.getenv("LME_API_URL", "http://localhost:8767")


def cli():
    parser = argparse.ArgumentParser(description="Living Memory Engine CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    # characters list
    p_list = sub.add_parser("characters", help="Character operations")
    sub_list = p_list.add_subparsers(dest="char_cmd", required=True)
    p_list_all = sub_list.add_parser("list", help="List all characters")

    # characters register
    p_reg = sub_list.add_parser("register", help="Register a new character")
    p_reg.add_argument("character_id", help="Unique character identifier")
    p_reg.add_argument("card_path", help="Path to character card YAML (base_traits)")

    # ingest
    p_ingest = sub.add_parser("ingest", help="Ingest a session")
    p_ingest.add_argument("character_id")
    p_ingest.add_argument("session_json", help="Path to session JSON file")

    # context
    p_ctx = sub.add_parser("context", help="Get character context")
    p_ctx.add_argument("character_id")
    p_ctx.add_argument("--limit", type=int, default=5, help="Number of recent episodes")

    # traits
    p_traits = sub.add_parser("traits", help="Show effective traits")
    p_traits.add_argument("character_id")

    # forget
    p_forget = sub.add_parser("forget", help="Forget episodes")
    p_forget.add_argument("character_id")
    p_forget.add_argument("--episode-id", help="Specific episode to forget")
    p_forget.add_argument("--query", help="Search query to match episodes")
    p_forget.add_argument("--rollback", action="store_true", help="Rollback trait deltas")

    args = parser.parse_args()

    # Dispatch
    api = DEFAULT_API
    try:
        if args.command == "characters" and args.char_cmd == "list":
            resp = requests.get(f"{api}/character/{args.character_id}" if hasattr(args, 'character_id') else f"{api}/characters")
            # We'll implement /characters list later; for now direct DB not supported
            print("Not implemented: call /character/<id> directly")
            return

        elif args.command == "characters" and args.char_cmd == "register":
            register_character(api, args.character_id, args.card_path)

        elif args.command == "ingest":
            ingest_session(api, args.character_id, args.session_json)

        elif args.command == "context":
            get_context(api, args.character_id, args.limit)

        elif args.command == "traits":
            get_traits(api, args.character_id)

        elif args.command == "forget":
            forget_episodes(api, args.character_id, args.episode_id, args.query, args.rollback)

        else:
            parser.error("Unknown command")
    except requests.HTTPError as e:
        print(f"Error: {e.response.status_code} - {e.response.text}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


def register_character(api: str, character_id: str, card_path: str):
    # Load YAML
    with open(card_path, 'r', encoding='utf-8') as f:
        data = yaml.safe_load(f)
    if 'base_traits' in data:
        base_traits = data['base_traits']
    else:
        # Assume entire doc is base_traits if top-level keys are trait names
        base_traits = data
    # Validate that values are floats
    for k, v in base_traits.items():
        if not isinstance(v, (int, float)):
            raise ValueError(f"Trait {k} must be numeric")
    payload = {
        "id": character_id,
        "name": character_id,  # placeholder
        "base_traits": base_traits,
        "current_deltas": {}
    }
    resp = requests.post(f"{api}/character/register", json=payload)
    resp.raise_for_status()
    print(resp.json())


def ingest_session(api: str, character_id: str, session_json: str):
    with open(session_json, 'r', encoding='utf-8') as f:
        data = json.load(f)
    payload = {
        "character_id": character_id,
        "session_id": data.get("session_id", os.urandom(8).hex()),
        "messages": data["messages"],
        "metadata": data.get("metadata", {})
    }
    resp = requests.post(f"{api}/ingest", json=payload)
    resp.raise_for_status()
    result = resp.json()
    print(f"Episode stored: {result['episode_id']} (salience {result['salience']:.3f})")
    print("Effective traits:", result["effective_traits"])


def get_context(api: str, character_id: str, limit: int):
    resp = requests.get(f"{api}/character/{character_id}/context", params={"limit": limit})
    resp.raise_for_status()
    data = resp.json()
    print(f"Character: {data['character_id']}")
    print("Effective traits:", data["effective_traits"])
    print(f"\nRecent episodes (top {limit}):")
    for ep in data.get("recent_episodes", []):
        print(f"- {ep['id']} (salience {ep['salience']:.3f}): {ep['summary_json'][:100]}...")


def get_traits(api: str, character_id: str):
    resp = requests.get(f"{api}/character/{character_id}/traits")
    resp.raise_for_status()
    data = resp.json()
    print(f"Effective traits for {character_id}:")
    for trait, value in data["effective_traits"].items():
        print(f"  {trait}: {value:.3f}")


def forget_episodes(api: str, character_id: str, episode_id: str | None, query: str | None, rollback: bool):
    payload = {"character_id": character_id, "rollback_deltas": rollback}
    if episode_id:
        payload["episode_id"] = episode_id
    if query:
        payload["query"] = query
    resp = requests.post(f"{api}/lme-forget", json=payload)
    resp.raise_for_status()
    result = resp.json()
    print(f"Forgotten {result['forgotten_episodes']} episodes (rollback: {result['rollback_applied']})")


if __name__ == "__main__":
    cli()
