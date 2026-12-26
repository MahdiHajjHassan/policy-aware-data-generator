"""Deterministic synthetic rows for role-specific interface tests."""

import hashlib
import json
import re
from pathlib import Path

__all__ = ["Policy", "PolicyError", "load_json"]


class PolicyError(ValueError):
    """An invalid policy or a request outside its declared scope."""


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise PolicyError(f"duplicate JSON key: {key!r}")
        result[key] = value
    return result


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=_unique)


def _keys(obj, required, optional=()):
    if not isinstance(obj, dict):
        raise PolicyError("expected an object")
    missing = set(required) - obj.keys()
    extra = obj.keys() - set(required) - set(optional)
    if missing or extra:
        raise PolicyError(
            f"missing keys {sorted(missing)}, unexpected keys {sorted(extra)}"
        )


def _names(obj, label):
    if not isinstance(obj, dict) or not obj:
        raise PolicyError(f"{label} must be a nonempty object")
    for key in obj:
        if not isinstance(key, str) or not re.fullmatch(
            r"[A-Za-z_][A-Za-z0-9_-]*", key
        ):
            raise PolicyError(f"invalid {label} name: {key!r}")


def _refs(names, valid, label):
    if not isinstance(names, list) or not all(isinstance(n, str) for n in names):
        raise PolicyError(f"{label} must be an array of names")
    if len(names) != len(set(names)) or not set(names) <= valid.keys():
        raise PolicyError(f"duplicate or unknown name in {label}")
    return set(names)


def _field(spec):
    _keys(spec, ["type"], ["min", "max", "values"])
    kind = spec["type"]
    if kind == "choice":
        _keys(spec, ["type", "values"])
        values = spec["values"]
        if (
            not isinstance(values, list)
            or not values
            or not all(isinstance(v, str) and v for v in values)
        ):
            raise PolicyError("choice requires nonempty strings")
        return kind, tuple(values)
    if kind == "integer":
        _keys(spec, ["type", "min", "max"])
        low, high = spec["min"], spec["max"]
        if type(low) is not int or type(high) is not int or not low <= high:
            raise PolicyError("expected integers with min <= max")
        return kind, (low, high)
    if kind not in ("id", "region", "email", "boolean"):
        raise PolicyError(f"unknown field type: {kind!r}")
    _keys(spec, ["type"])
    return kind, ()


def _allowed(rule, fields, role=False):
    _keys(rule, ["allow", "regions"] if role else ["allow"], ["deny"])
    return _refs(rule["allow"], fields, "allow") - _refs(
        rule.get("deny", []), fields, "deny"
    )


class Policy:
    """Validate the complete configuration before allowing any output."""

    def __init__(self, config: dict):
        _keys(config, ["version", "fields", "roles", "regions"])
        if type(config["version"]) is not int or config["version"] != 1:
            raise PolicyError("expected version 1")
        for key in ("fields", "roles", "regions"):
            _names(config[key], key)
        self._fields = {k: _field(v) for k, v in config["fields"].items()}
        regions = {k: _allowed(v, self._fields) for k, v in config["regions"].items()}
        self._columns = {}
        for role, rule in config["roles"].items():
            granted = _allowed(rule, self._fields, role=True)
            scopes = _refs(rule["regions"], regions, "regions")
            if not scopes:
                raise PolicyError(f"no regions for {role}")
            for region in sorted(scopes):
                visible = granted & regions[region]
                if not visible:
                    raise PolicyError(f"no visible fields for {role}/{region}")
                self._columns[role, region] = tuple(
                    k for k in self._fields if k in visible
                )

    @classmethod
    def load(cls, path):
        return cls(load_json(path))

    def columns(self, role: str, region: str) -> tuple[str, ...]:
        try:
            return self._columns[role, region]
        except KeyError:
            raise PolicyError(f"scope denied: {role}/{region}") from None

    def snapshot(self) -> dict[str, list[str]]:
        return {f"{r}/{s}": list(self._columns[r, s]) for r, s in sorted(self._columns)}

    def rows(self, role: str, region: str, count: int = 5, seed: int = 0):
        """Stream only allowed columns. Values are stable across field reordering."""
        columns = self.columns(role, region)
        if type(count) is not int or not 1 <= count <= 100000:
            raise PolicyError("count must be between 1 and 100000")
        if type(seed) is not int:
            raise PolicyError("seed must be an integer")
        return (
            {k: self._value(k, role, region, seed, i) for k in columns}
            for i in range(1, count + 1)
        )

    def _value(self, field, role, region, seed, index):
        kind, params = self._fields[field]
        if kind == "region":
            return region
        # Separate each field's stream so adding a column cannot shift other values.
        key = f"{seed}/{role}/{region}/{field}/{index}".encode()
        token = hashlib.sha256(key).hexdigest()
        if kind == "id":
            return f"{token[:8]}-{index}"
        if kind == "email":
            return f"fixture-{token[:10]}@example.invalid"
        n = int(token, 16)
        if kind == "choice":
            return params[n % len(params)]
        if kind == "integer":
            low, high = params
            return low + n % (high - low + 1)
        return bool(n % 2)
