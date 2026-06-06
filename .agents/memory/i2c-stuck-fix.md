---
name: I2C deal stuck root cause
description: Why I2C approve_done was silently failing and how it was fixed
---

# Root Cause: sqlite3.Row .get() failure

## The bug
TicketDoneApprovalView.__init__ stored ticket_data as raw sqlite3.Row. All .get() calls raised AttributeError. Error handler then tried interaction.response.edit_message() on already-responded interaction — second failure. User saw "Processing..." but nothing more.

## Fix applied
1. TicketDoneApprovalView.__init__: self.ticket_data = dict(ticket_data) if ticket_data else {}
2. get_exchange_rate() in database.py: return dict(result[0]) instead of return result[0]
3. Error handler: changed interaction.response.edit_message() to interaction.followup.send(..., ephemeral=True)

**Why:** sqlite3.Row supports [] access and .keys() but NOT .get(). Always convert to dict immediately on storage.
**How to apply:** Whenever a sqlite3.Row is stored as instance variable on a View class, wrap with dict() in __init__.
