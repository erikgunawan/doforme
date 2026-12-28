"""PreToolUse gate for doforme worker children. A marked worker gets the full check, and each call it
allows counts toward the stage's turn limit (max_turns tool calls). An unmarked
call is allowed for ordinary sessions, but denied when the hook input names a doforme worker
agent: a worker the runtime did not start has no approved scope."""
import json
import os
from pathlib import Path
import sys
import uuid

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine/scripts'))
from antigravity_runtime import claim_turn, guard_call
from workflow_state import write_json


WORKERS = {'doforme-reader', 'doforme-fixer', 'doforme-tester', 'doforme-inspector'}
AGENT_KEYS = ('agent', 'agentName', 'agent_name', 'agentId', 'agent_id')


def named_agents(event):
    """Agent names in the hook input, at the top level or one level down."""
    found = set()
    for holder in [event, *(v for v in event.values() if isinstance(v, dict))] if isinstance(event, dict) else []:
        for key in AGENT_KEYS:
            value = holder.get(key)
            if isinstance(value, dict):
                value = value.get('name')
            if isinstance(value, str):
                found.add(value.strip().lower())
    return found


def main():
    marker = os.environ.get('DOFORME_AGY_GUARD')
    if marker is None:
        try:
            event = json.loads(sys.stdin.read(150001) or '{}')
        except ValueError:
            event = {}
        # An ordinary session keeps its own policy; a worker launched by hand does not run.
        print(json.dumps({'decision': 'deny' if named_agents(event) & WORKERS else 'allow'}))
        return 0
    decision = 'deny'
    try:
        policy = json.loads(marker)
        raw = sys.stdin.read(150001)
        if len(raw) > 150000:
            raise ValueError('Oversized hook input')
        event = json.loads(raw)
        if (Path(policy['receipts']) / 'denied').exists():
            raise ValueError('A previous denial stopped this worker')
        call = event['toolCall']
        canonical = guard_call(call['name'], call['args'], policy['repo'], policy['skills'], policy)
        # Each allowed call takes one of the stage's max_turns slots; past the last one the call is
        # refused and, as for any denial, the worker's later calls are too.
        if not claim_turn(policy['receipts'], policy['config']['max_turns']):
            raise ValueError('Turn limit reached')
        decision = 'allow'
    except (ValueError, KeyError, TypeError, OSError, AttributeError):
        canonical = None
        try:
            descriptor = os.open(Path(policy['receipts']) / 'denied', os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            os.close(descriptor)
        except (ValueError, KeyError, TypeError, OSError, UnboundLocalError):
            pass
    try:
        receipt = {'step': event.get('stepIdx'), 'call': canonical, 'decision': decision}
        write_json(Path(policy['receipts']) / ('guard-' + str(uuid.uuid4()) + '.json'), receipt)
    except (ValueError, KeyError, TypeError, OSError, UnboundLocalError):
        decision = 'deny'
    print(json.dumps({'decision': decision}))
    return 0


if __name__ == '__main__':
    sys.exit(main())
