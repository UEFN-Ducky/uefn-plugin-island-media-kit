"""Match frozen stats exactly across lossless browser transport."""


def _canonical_integer(value):
    if type(value) is int:
        return value
    if type(value) is str:
        try:
            parsed = int(value)
        except ValueError:
            return None
        if str(parsed) == value:
            return parsed
    return None


def frozen_stat_matches(exact, frozen):
    if not isinstance(exact, dict) or not isinstance(frozen, dict) or set(exact) != set(frozen):
        return False
    for key, value in exact.items():
        expected = _canonical_integer(value)
        observed = _canonical_integer(frozen[key])
        if expected is None or observed is None or observed != expected:
            return False
    return True
