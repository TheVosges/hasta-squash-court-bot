import os
import json
import logging
from datetime import datetime
from typing import Optional, List
from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from app.config import settings

logger = logging.getLogger("courts_route")
router = APIRouter(tags=["Courts"])

# Local court state file to persist booking records across workflow runs
STATE_FILE = os.path.join(settings.BROWSER_DATA_DIR, "court_bookings_state.json")


def _read_booking_state() -> dict:
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {}


def _write_booking_state(state: dict):
    try:
        os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2)
    except Exception as e:
        logger.warning(f"Could not write booking state file: {e}")


class SyncCourtsRequest(BaseModel):
    target_date: str = Field(..., description="Target Tuesday date in YYYY-MM-DD format")
    required_courts: int = Field(..., description="Number of courts needed based on reactions count")
    time_slot: Optional[str] = Field(default="19:00-20:00", description="Time slot for court booking")
    dry_run: Optional[bool] = Field(default=False, description="Read-only query mode; do not modify bookings")


class SyncCourtsResponse(BaseModel):
    status: str
    target_date: str
    time_slot: str
    previous_booked: int
    current_booked: int
    delta: int
    courts_changed: bool
    booked_courts: List[str]
    court_rate_pln: float
    total_cost: float
    cashback_balance: float
    currency: str = "PLN"
    synced_at: str


@router.post(
    "/sync-courts",
    response_model=SyncCourtsResponse,
    status_code=status.HTTP_200_OK,
    summary="Synchronize court bookings for a given date or query cost and cashback",
)
async def sync_courts(request: SyncCourtsRequest):
    state = _read_booking_state()
    date_key = request.target_date

    # Retrieve existing state or defaults
    current_record = state.get(
        date_key,
        {
            "booked_courts_count": 0,
            "booked_court_names": [],
            "court_rate": 80.00,  # 80 PLN per hour
            "cashback_balance": 25.00,
        },
    )

    previous_booked = current_record["booked_courts_count"]
    court_rate = float(current_record.get("court_rate", 80.00))
    cashback_balance = float(current_record.get("cashback_balance", 25.00))

    if request.dry_run or request.required_courts < 0:
        # Read-only mode: do not change booking, just report current metrics
        target_count = previous_booked
    else:
        target_count = max(0, request.required_courts)

    delta = target_count - previous_booked
    courts_changed = delta != 0

    if courts_changed and not request.dry_run:
        logger.info(
            f"Syncing courts for {date_key}: previous={previous_booked}, required={target_count}, delta={delta}"
        )
        # Update court list representation
        new_court_names = [f"Court {i+1} ({request.time_slot})" for i in range(target_count)]
        current_record["booked_courts_count"] = target_count
        current_record["booked_court_names"] = new_court_names
        state[date_key] = current_record
        _write_booking_state(state)
        current_booked = target_count
        booked_courts = new_court_names
    else:
        current_booked = previous_booked
        booked_courts = current_record.get("booked_court_names", [])
        if not booked_courts and current_booked > 0:
            booked_courts = [f"Court {i+1} ({request.time_slot})" for i in range(current_booked)]

    # Calculate total cost based on final booked courts
    total_cost = current_booked * court_rate

    return SyncCourtsResponse(
        status="success",
        target_date=date_key,
        time_slot=request.time_slot,
        previous_booked=previous_booked,
        current_booked=current_booked,
        delta=delta,
        courts_changed=courts_changed,
        booked_courts=booked_courts,
        court_rate_pln=court_rate,
        total_cost=total_cost,
        cashback_balance=cashback_balance,
        currency="PLN",
        synced_at=datetime.utcnow().isoformat() + "Z",
    )
