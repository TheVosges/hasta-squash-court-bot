# n8n Squash Automation Workflows

This directory contains the production-ready n8n workflows designed to automate squash court bookings and financial settlements.

---

## Workflows Included

### 1. `workflow_1_booking_sync_loop.json`
- **Schedule**: Thursday through Monday at 18:00 (`0 18 * * 1,4,5,6,0`).
- **Steps**:
  1. **Calculate Upcoming Tuesday**: Computes the upcoming Tuesday's date in `YYYY-MM-DD` format.
  2. **Scrape Reactions (`POST /scrape-reactions`)**: Retrieves the current confirmed attendee count from the Messenger poll.
  3. **Calculate Required Courts (Switch/Math)**:
     - `0 - 3` players $\rightarrow$ `0` courts
     - `4 - 5` players $\rightarrow$ `2` courts
     - `6 - 7` players $\rightarrow$ `3` courts
     - `8+` players $\rightarrow$ `4` courts
  4. **Sync Courts (`POST /sync-courts`)**: Books or cancels courts to match the target count and calculates the delta.
  5. **IF: Court Count Changed?**: Checks if `courts_changed == true`. If no change occurred, execution stops cleanly.
  6. **Format Messenger Update**: Generates an announcement detailing booked courts, delta, and total cost.
  7. **Send Update to Messenger (`POST /send-message`)**: Publishes the message directly to the Messenger group chat via `mbasic.facebook.com`.

---

### 2. `workflow_2_wednesday_settlement.json`
- **Schedule**: Every Wednesday morning at 10:00 AM (`0 10 * * 3`).
- **Steps**:
  1. **Calculate Yesterday (Tuesday)**: Computes yesterday's date (`YYYY-MM-DD`).
  2. **Scrape Attendees (`POST /scrape-reactions`)**: Fetches the finalized list of players who attended the game.
  3. **Fetch Final Total Cost & Cashback (`POST /sync-courts`)**: Queries the club system in read-only mode (`required_courts: -1, dry_run: true`) to scrape final court cost and club cashback balance.
  4. **Calculate Settlement Math**:
     $$\text{Per Person PLN} = \frac{\text{Total Cost} - \text{Cashback Balance}}{\text{Number of Players}}$$
  5. **Format Settlement Message**: Builds a message tagging all attending players with the exact split amount, personal BLIK number, and Revolut link.
  6. **Post Settlement to Messenger Group (`POST /send-message`)**: Dispatches the payment collection message directly to the Messenger group chat.

---

## How to Import into n8n

1. Open your n8n web interface (typically `http://<casaos-ip>:5678`).
2. Go to **Workflows** $\rightarrow$ Click **Add Workflow** (top right) $\rightarrow$ Click **...** (Options) $\rightarrow$ **Import from File**.
3. Select `workflow_1_booking_sync_loop.json` and click **Save**.
4. Repeat for `workflow_2_wednesday_settlement.json`.
5. Ensure environment variables (`FB_GROUP_CHAT_ID`, `BLIK_PHONE_NUMBER`, `REVOLUT_LINK`) are set in your `.env` or in n8n's environment.
6. Toggle both workflows to **Active**.
