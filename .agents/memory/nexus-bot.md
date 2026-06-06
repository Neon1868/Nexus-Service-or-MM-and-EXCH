---
name: Team Nexus Bot Architecture
description: Key IDs, owner-only patterns, break roles, recovery token flow, and fine/master-log system design decisions
---

## Owner IDs (STRICT_OWNERS)
`STRICT_OWNERS = [1370365588383465700, 1370365588383465704, 1343231116806590525]`
Third ID is neon776945 (actual bot owner). Used to guard `.admin`, `.fp`, `.antinuke`, `.stoken`, `.fine reset`, `.fine panel`, `.setmasterlog`.

**Why:** User explicitly requires bot management to be owner-only, not just admin-only.

## Break Panel Role IDs
`BREAK_ROLE_1_ID = 1512440525095964702`
`BREAK_ROLE_2_ID = 1510839893042004148`
When staff takes break: ALL roles stripped, only these 2 given. On return, all roles fully restored from DB.

**Why:** User specified exact role IDs and wants complete role swap (not partial).

## Staff Recovery Flow
`.stoken @user` (owner only) → stores old user's ALL roles in `recovery_tokens` DB table → sends 16-char token to target DM.
Token redemption (`.srpanel` → button → modal) → gives roles to `interaction.user` (new account), strips all roles from old user.

**Why:** Recovery is for account switching. New user gets the stored roles; old account is cleaned up.

## Tax "Already Paid" Bug Fix
Tax pay check must query `status IN ('pending', 'manual_review')` — not just 'pending'. USDT payments go to 'manual_review', causing users to re-submit.

## Master Log System
`send_master_log(guild, event_type, ...)` in main.py — stores to DB and posts to configured channel.
Setup: `.setmasterlog #channel` (owner only). View: `.masterlogs [limit]`.
Called at: TICKET_CLOSED, TICKET_DELETED, TICKET_RENAMED, TAKE_BREAK, REMOVE_BREAK, FINE_ISSUED, STAFF_RECOVERY.

## Fine System
`.fine` group with subcommands: (no subcommand)=balance, `issue`, `pay`, `history`, `list`, `reset`, `panel`.
`issue`/`reset`/`panel` = admin/owner only. `pay` uses `FinePayCurrencyView` (LTC auto-detect, USDT manual).
Fine settings stored in `fine_settings` table; ledger in `fine_ledger`; charges in `fine_charges`.

## DB Tables Added (this session)
`fine_settings`, `fine_ledger`, `fine_charges`, `fine_payments`, `master_logs`, `master_log_config`, `recovery_tokens`
Also added `get_break_logs_channel` reference in `_log_break_event` — needs implementing or using existing logs channel.
