---
name: Tax System Architecture
description: How the tax system works — formula, DB tables, commands, blockchain polling
---

# Tax System

## Formula
- Only for I2C/C2I exchange deals (not C2C or MM)
- rate_gap = I2C_rate - C2I_rate (spread per dollar)
- profit_inr = rate_gap x deal_amount_usd
- tax_inr = profit_inr x tax_rate / 100 (default 5%)
- Tax recorded automatically in approve_done after each deal

## DB Tables
- tax_settings: guild_id, tax_rate, ltc_address, usdt_bep20_address, logs_channel_id, report_role_ids
- tax_ledger: guild_id, user_id, total_tax_due, total_tax_paid (UNIQUE guild+user)
- tax_charges: per-deal records with i2c_rate, c2i_rate, rate_gap, profit_inr, tax_inr
- tax_payments: pending/confirmed payment tracking with txid, confirmations, status

## Commands
- .tax [@user] — summary (exchanger/owner only)
- .tax history [@user] — charge history
- .tax pay — LTC auto-detect / USDT manual + Raise Report thread
- .tax panel — overview + settings (owner only)
- .tax setrate/setltc/setusdt/setlogs/setroles — settings (owner)
- .tax add/deduct/markpaid/reset @user — manual adjustments (owner)

## Background Tasks (started in on_ready)
- check_giveaways: tasks.loop(minutes=1) — auto-end expired giveaways
- poll_tax_payments: tasks.loop(seconds=60) — poll LTC via BlockCypher, 2 confirmations to confirm
