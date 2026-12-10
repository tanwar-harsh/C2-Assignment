_VISIBILITY: dict[str, frozenset[str]] = {
    "hr": frozenset({"hr", "all"}),
    "finance": frozenset({"finance", "all"}),
    "general": frozenset({"all"}),
}


def allowed_teams(team: str) -> frozenset[str]:
    """Teams whose documents `team` may read. Unknown team fails closed (empty set)."""
    return _VISIBILITY.get(team, frozenset())
