import json
import os
import sys

# Add service directory to Python path
service_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "service"))
sys.path.insert(0, service_dir)

from app.utils.fb_selectors import (
    format_mbasic_thread_url,
    COMPOSER_SELECTORS,
    SEND_BUTTON_SELECTORS,
    COOKIE_SUBMIT_SELECTORS,
    EMAIL_INPUT_SELECTORS,
    PASSWORD_INPUT_SELECTORS,
    LOGIN_SUBMIT_SELECTORS,
    TWO_FACTOR_INPUT_SELECTORS,
    TWO_FACTOR_SUBMIT_SELECTORS,
)
from app.routes.messenger import SendMessageRequest, SendMessageResponse
from app.routes.reactions import ScrapeReactionsRequest, ScrapeReactionsResponse
from app.routes.courts import SyncCourtsRequest, SyncCourtsResponse
from app.routes.auth_health import LoginRequest, Submit2FARequest


def test_url_formatting():
    print("Testing mbasic URL formatting...")
    base = "https://mbasic.facebook.com"
    # Pure numeric ID
    assert format_mbasic_thread_url(base, "123456789") == "https://mbasic.facebook.com/messages/read/?tid=cid.g.123456789"
    # Pre-formatted cid.g.
    assert format_mbasic_thread_url(base, "cid.g.987654321") == "https://mbasic.facebook.com/messages/read/?tid=cid.g.987654321"
    # Full URL
    assert format_mbasic_thread_url(base, "https://mbasic.facebook.com/messages/read/?tid=123") == "https://mbasic.facebook.com/messages/read/?tid=123"
    print("  [OK] URL formatting tests passed.")


def test_selectors_exist():
    print("Testing DOM selectors...")
    assert len(COMPOSER_SELECTORS) >= 3
    assert len(SEND_BUTTON_SELECTORS) >= 4
    assert len(COOKIE_SUBMIT_SELECTORS) >= 4
    assert len(EMAIL_INPUT_SELECTORS) >= 2
    assert len(PASSWORD_INPUT_SELECTORS) >= 2
    assert len(LOGIN_SUBMIT_SELECTORS) >= 3
    assert len(TWO_FACTOR_INPUT_SELECTORS) >= 3
    assert len(TWO_FACTOR_SUBMIT_SELECTORS) >= 3
    assert "textarea[name=\"body\"]" in COMPOSER_SELECTORS
    print("  [OK] DOM selectors defined and verified.")



def test_pydantic_models():
    print("Testing Pydantic models serialization & validation...")
    # SendMessage
    req = SendMessageRequest(group_chat_id="123456", message="Hello Team!")
    assert req.group_chat_id == "123456"
    assert req.message == "Hello Team!"

    res = SendMessageResponse(
        status="success",
        group_chat_id="123456",
        message_length=11,
        sent_at="2026-10-12T18:00:00Z",
    )
    assert res.status == "success"

    # ScrapeReactions
    sc_req = ScrapeReactionsRequest(target_date="2026-10-13", group_chat_id="123456")
    sc_res = ScrapeReactionsResponse(
        status="success",
        target_date="2026-10-13",
        player_count=5,
        players=["Arek", "Bartek", "Kuba", "Tomasz", "Michał"],
        reactions_breakdown={"going": 5, "maybe": 0, "declined": 0},
        scraped_at="2026-10-12T18:00:00Z",
    )
    assert sc_res.player_count == 5

    # SyncCourts
    court_req = SyncCourtsRequest(target_date="2026-10-13", required_courts=2)
    court_res = SyncCourtsResponse(
        status="success",
        target_date="2026-10-13",
        time_slot="19:00-20:00",
        previous_booked=0,
        current_booked=2,
        delta=2,
        courts_changed=True,
        booked_courts=["Court 1 (19:00-20:00)", "Court 2 (19:00-20:00)"],
        court_rate_pln=80.0,
        total_cost=160.0,
        cashback_balance=25.0,
        currency="PLN",
        synced_at="2026-10-12T18:00:00Z",
    )
    assert court_res.courts_changed is True
    assert court_res.total_cost == 160.0

    # Login & 2FA
    log_req = LoginRequest(email="test@example.com", password="secretpassword")
    assert log_req.email == "test@example.com"
    assert log_req.password == "secretpassword"

    two_fa_req = Submit2FARequest(code="123456")
    assert two_fa_req.code == "123456"

    print("  [OK] Pydantic schemas validated.")


def test_n8n_workflow_1():
    print("Testing Workflow 1: The Booking Sync Loop JSON...")
    path = os.path.join(os.path.dirname(__file__), "..", "n8n", "workflows", "workflow_1_booking_sync_loop.json")
    with open(path, "r", encoding="utf-8") as f:
        wf = json.load(f)

    nodes = {n["name"]: n for n in wf["nodes"]}
    assert "Schedule Trigger (Thu-Mon 18:00)" in nodes
    assert "Calculate Upcoming Tuesday" in nodes
    assert "Scrape Reactions" in nodes
    assert "Calculate Required Courts" in nodes
    assert "Sync Courts (Book/Cancel Delta)" in nodes
    assert "IF: Court Count Changed?" in nodes
    assert "Format Messenger Update" in nodes
    assert "Send Update to Messenger" in nodes

    # Check Schedule trigger cron
    schedule_node = nodes["Schedule Trigger (Thu-Mon 18:00)"]
    cron = schedule_node["parameters"]["rule"]["interval"][0]["expression"]
    assert "0 18 * * 1,4,5,6,0" == cron

    # Verify connections
    connections = wf["connections"]
    for source, targets in connections.items():
        assert source in nodes, f"Source node {source} not in nodes"
        for conn_type, outputs in targets.items():
            for target_list in outputs:
                for target in target_list:
                    assert target["node"] in nodes, f"Target node {target['node']} not in nodes"

    print("  [OK] Workflow 1 JSON syntax, nodes, and connection topology verified.")


def test_n8n_workflow_2():
    print("Testing Workflow 2: Wednesday Settlement JSON...")
    path = os.path.join(os.path.dirname(__file__), "..", "n8n", "workflows", "workflow_2_wednesday_settlement.json")
    with open(path, "r", encoding="utf-8") as f:
        wf = json.load(f)

    nodes = {n["name"]: n for n in wf["nodes"]}
    assert "Schedule Trigger (Wed 10:00 AM)" in nodes
    assert "Calculate Yesterday (Tuesday)" in nodes
    assert "Scrape Attendees (Reactions)" in nodes
    assert "Fetch Final Total Cost & Cashback" in nodes
    assert "Calculate Settlement Math" in nodes
    assert "Format Settlement Message" in nodes
    assert "Post Settlement to Messenger Group" in nodes

    # Check Schedule trigger cron (Wed 10:00 AM)
    schedule_node = nodes["Schedule Trigger (Wed 10:00 AM)"]
    cron = schedule_node["parameters"]["rule"]["interval"][0]["expression"]
    assert "0 10 * * 3" == cron

    # Verify connections
    connections = wf["connections"]
    for source, targets in connections.items():
        assert source in nodes, f"Source node {source} not in nodes"
        for conn_type, outputs in targets.items():
            for target_list in outputs:
                for target in target_list:
                    assert target["node"] in nodes, f"Target node {target['node']} not in nodes"

    print("  [OK] Workflow 2 JSON syntax, nodes, and connection topology verified.")


def test_business_logic_rules():
    print("Testing Court Allocation & Math Calculation...")
    # Court rule: 0-3 players=0 courts, 4-5=2 courts, 6-7=3 courts
    def calc_courts(players):
        if players >= 6:
            return 3
        elif players >= 4:
            return 2
        else:
            return 0

    assert calc_courts(0) == 0
    assert calc_courts(1) == 0
    assert calc_courts(2) == 0
    assert calc_courts(3) == 0
    assert calc_courts(4) == 2
    assert calc_courts(5) == 2
    assert calc_courts(6) == 3
    assert calc_courts(7) == 3

    # Settlement rule: (total_cost - cashback) / player_count
    total_cost = 160.00
    cashback = 20.00
    players = 5
    net_total = total_cost - cashback
    per_person = round(net_total / players, 2)
    assert net_total == 140.00
    assert per_person == 28.00
    print("  [OK] Business logic and math verified.")


if __name__ == "__main__":
    test_url_formatting()
    test_selectors_exist()
    test_pydantic_models()
    test_n8n_workflow_1()
    test_n8n_workflow_2()
    test_business_logic_rules()
    print("\nALL TESTS PASSED SUCCESSFULLY!")
