"""Step 9 (optional): print 1 synthetic ticket per second as JSON.

`make kafka-stream` pipes this output into Kafka's own console producer,
so no Python Kafka library is needed.
"""

import json
import random
import time
from datetime import datetime, timezone

from triage.generate_tickets import make_ticket

COLUMNS = ["id", "created_at", "customer_tier", "channel", "language",
           "subject", "body", "category", "priority"]

if __name__ == "__main__":
    rng = random.Random()  # no seed: each run streams different tickets
    ticket_id = int(time.time())  # far above the CSV ids (1 to 500)
    try:
        while True:
            now = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
            ticket = make_ticket(rng, ticket_id, now)
            row = {column: ticket[column] for column in COLUMNS}
            # flush: send the line now instead of waiting for a full buffer
            print(json.dumps(row, default=str), flush=True)
            ticket_id += 1
            time.sleep(1)
    except (KeyboardInterrupt, BrokenPipeError):
        pass
