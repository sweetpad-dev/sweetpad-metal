"""Execute independent runtime observations in a single Metal process."""
import json
import subprocess


def batch(runner, cases):
    if not cases:
        return {}
    payload = {key: list(map(str, args)) for key, args in cases.items()}
    result = subprocess.run([runner, "batch"], input=json.dumps(payload), text=True,
                            capture_output=True, check=True)
    observations = json.loads(result.stdout)
    if set(observations) != set(payload):
        raise ValueError("the GPU runner omitted a requested observation")
    return observations
