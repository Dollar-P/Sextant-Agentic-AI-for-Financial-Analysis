"""Agent contract: manifest valid, prompt renders with no unknown variables, mock run valid for every asset type."""
from tests.agent_contract import check_agent


def test_agent_contract(fresh_db):
    check_agent("news_researcher")
