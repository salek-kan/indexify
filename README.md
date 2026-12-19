# Indexify a Global Index & IPO Exit Watcher (Termux-Ready)

**Indexify** is a fast, pure-Python-stdlib market watcher built to run on
**Android via Termux** (inside `tmux` with a wake-lock) or on any desktop/server.
It monitors **Casablanca Stock Exchange (CSE)** equities by **ISIN** (including
Day-1 IPOs like **WATEC S.A.**, ticker `WTC`, ISIN `MA0000012924`, debuting
**December 24, 2026 at 255 MAD**), Moroccan indices (**MASI**), and **global
indices/equities** (`^GSPC`, `^IXIC`, `^FCHI`, `^GDAXI`, `^FTSE`, `^N225`, etc.)
and sends instant mobile push alerts via **`ntfy.sh`**, **Telegram**, or native
**Termux** notifications.

Zero `pip install` packages required — uses only Python's standard library.

---

## 1. Install & Update on Android Termux via GitHub

1. Install **Termux** from **F-Droid** (do not use the outdated Play Store build).
2. Disable Android battery optimization:
   **Settings -> Apps -> Termux -> Battery -> Unrestricted** (same for **ntfy**).
3. Clone your GitHub repository directly into Termux home:
   ```bash
   pkg update && pkg upgrade -y
   pkg install -y python tmux git
   git clone https://github.com/<YOUR_USER>/<YOUR_REPO>.git ~/indexify
   cd ~/indexify
   chmod +x ops/*.sh
   ```
4. Whenever you edit profiles or code on PC/GitHub, pull updates on your phone in
   one command:
   ```bash
   cd ~/indexify && git pull
   ```

---

## 2. Configure Your Inputs (Shares, Gradient & Alert Channel)

All target prices ("gradient"), share counts, tranche splits, fees/tax, stop
levels, and alert channels are **configurable inputs** — nothing is hardcoded.

> **Security Tip:** Profiles named `profiles/my_*.json`, `profiles/local_*.json`,
> `profiles/custom_*.json`, and `.env` are gitignored so your private `ntfy`
> topics and Telegram tokens are never pushed to GitHub.

### Option A: Interactive Wizard (Fastest)
```bash
python watch.py init --out profiles/my_watec.json
```

### Option B: Copy & Edit the Preset (defeault WATEC)
```bash
cp profiles/watec_wtc.json profiles/my_watec.json
nano profiles/my_watec.json
```
Fill in:
1. **Your exact share count & exit gradient** (`total_shares`, `gradient`, `trailing.runner_pct`).
2. **Your preferred alert channel** (`notify.channels` + either `ntfy_topic` or `telegram_token` + `telegram_chat_id`).

### Option C: Override Any Input Directly via CLI Flags
```bash
python watch.py run \
  --profile profiles/watec_wtc.json \
  --shares 250 \
  --entry-price 255 \
  --gradient "306:15,355:20,395:30,405:15" \
  --channels console,ntfy \
  --ntfy-topic my-private-wtc-topic \
  --continuous
```

You can also pass percentage rungs relative to `entry_price`:
```bash
--gradient "+20%:15,+40%:25,+55%:30,+60%:10"
```

### Setting Up Push Alerts on Android

#### `ntfy.sh` (Recommended: Zero Bot Setup)
1. Install the **ntfy** Android app (Google Play or F-Droid).
2. Subscribe to a **hard-to-guess private topic name** (e.g. `wtc-exit-9f4a2c8e`).
3. Export `INDEXIFY_NTFY_TOPIC="wtc-exit-9f4a2c8e"` (or place it in your local
   gitignored profile) and enable `"channels": ["console", "ntfy"]`.

#### Telegram Bot API
1. Message `@BotFather` on Telegram -> `/newbot` -> copy the Bot Token.
2. Message your new bot once, then get your `chat_id` via
   `https://api.telegram.org/bot<TOKEN>/getUpdates`.
3. Export credentials in your Termux shell:
   ```bash
   export INDEXIFY_TELEGRAM_TOKEN="123456:ABC-DEF..."
   export INDEXIFY_TELEGRAM_CHAT_ID="987654321"
   ```
   and pass `--channels console,telegram`.

---

## 3. Test Live on Moroccan & Global Indexes Right Now

Before WATEC lists on **December 24, 2026**, verify live quotes across both
Casablanca and international indexes:

```bash
# Casablanca MASI index (Medias24 live JSON)
python watch.py check --profile profiles/cse_masi.json

# Live CSE equity by ISIN — Maroc Telecom (MA0000011488)
python watch.py check --profile profiles/cse_iam.json

# WATEC (MA0000012924) — safely reports PRE_LISTING until listing open
python watch.py check --profile profiles/watec_wtc.json

# Global indices (Yahoo Finance v8 live JSON)
python watch.py check --profile profiles/global_sp500.json
python watch.py check --profile profiles/global_cac40.json

# Quick ad-hoc check for ANY global index or equity
python watch.py check --symbol "^IXIC"
python watch.py check --symbol "^GDAXI"
```

### Run the Offline WATEC Listing-Day Dry Run
Simulate pre-listing wait -> 255 open -> +20% ceiling lock (306) -> heavy-volume
flipper break -> staged exit rungs up to 405 MAD -> overshoot peak 430 MAD ->
3% warning & 5% runner exit -> breakeven & hard stop:
```bash
python watch.py simulate \
  --profile profiles/watec_wtc.json \
  --tape profiles/watec_demo_tape.json \
  --shares 200 \
  --state-path state/sim_test.json
rm -f state/sim_test.json
```

---

## 4. When to Run This App & Continuous 24/7 Background Mode

### Exchange Schedule Guide

| Market | Profile Example | Working Hours (Local) | Off-Hours Behavior |
| :--- | :--- | :--- | :--- |
| **Casablanca Stock Exchange (CSE)** | `profiles/watec_wtc.json`, `profiles/cse_masi.json` | **Mon–Fri, 09:00–15:30** `Africa/Casablanca` | **Zero API calls**; sleeps straight until next open |
| **Euronext Paris (CAC 40)** | `profiles/global_cac40.json` | **Mon–Fri, 09:00–17:30** `Europe/Paris` | **Zero API calls**; sleeps straight until next open |
| **US Equities / S&P 500** | `profiles/global_sp500.json` | **Mon–Fri, 09:30–16:00** `America/New_York` | **Zero API calls**; sleeps straight until next open |
| **24/7 Testing or Crypto** | Any profile + `--always-open` | **Always Active** | Continuous |

* **No weekends, no closing hours, no 60s wake-up spam:** Outside working hours
  (nights, weekends, closing bell at `15:30`, and any dates listed in
  `schedule.holidays`), `--continuous` logs one `[sleep]` line with the exact
  next open timestamp and sleeps straight until the opening bell with **zero API
  requests**.

### Recommended WATEC IPO Timeline
* **Evening of Dec 23, 2026 (or anytime beforehand):** Start the watcher in
  `--continuous` mode inside Termux `tmux`. It sleeps silently overnight and
  over weekends with zero API calls and wakes up automatically at **09:00
  Casablanca time on Dec 24, 2026**.
* **Sessions 1–5 (Dec 24 – Dec 30, 2026):** Keep `daily_limit_pct` at `20.0`
  (CSE IPO ±20% static ceiling rule).
* **Session 6+:** Change `daily_limit_pct` to `10.0` (standard CSE daily limit)
  if you still hold shares.

### Running Continuously 24/7 on Android Termux

```bash
export INDEXIFY_NTFY_TOPIC="your-private-wtc-topic"
./ops/termux_start.sh profiles/my_watec.json
```

| Action | Command |
| :--- | :--- |
| **View live watcher screen** | `tmux attach -t indexify` |
| **Detach (keep running in background)** | Press **`Ctrl + B`**, release, then press **`D`** |
| **Tail logs without attaching** | `tail -f ~/indexify/logs/watcher.log` |
| **Stop watcher & release wake-lock** | `./ops/termux_stop.sh` |
| **Auto-start after phone reboot** | Install **Termux:Boot** (F-Droid), then run `mkdir -p ~/.termux/boot && cp ops/termux_boot_indexify.sh ~/.termux/boot/indexify.sh && chmod +x ~/.termux/boot/indexify.sh` |

### Running Continuously in the Background on Windows
```powershell
.\ops\run_background_windows.ps1 -Profile profiles/watec_wtc.json
```

---

## 5. How the Alert Engine Protects Your Position

* **Fast Direct-ISIN & Global Data Polling:** Uses Medias24 (`getStockInfo` by
  ISIN + `getMasiInfo` for MASI, with optional `cse_proxy` fallback) for CSE
  and Yahoo Finance v8 (`query1`/`query2` failover) for global indices.
* **Staged Profit Checkpoints:** One-time alerts for each rung in your input
  gradient, displaying live price, exact tranche shares to sell, gross
  proceeds, brokerage + VAT fees, capital-gains tax, and **net profit**.
* **Dynamic Peak & Overshoot Protection:** Tracks rolling `session_high` above
  `trailing.activation_price` (e.g. `400 MAD`) — keeps the runner tranche open
  while making new highs and alerts at `-3%` warning and `-5%` exit pullback.
* **Flipper-Break & Float Monitor:** Tracks cumulative share volume against
  `risk.float_shares` (`3,069,402` shares for WATEC's 54.5% float) and flags
  heavy-volume breaks below the `+20%` static daily ceiling.
* **Downside Guards:** Alerts when price approaches or drops back to breakeven
  (`260.10 MAD` or auto-computed from fees) and fires a `CRITICAL` alert if
  your `hard_stop_price` is breached.
* **State Persistence & Feed Health:** Saves triggered rungs, `session_high`,
  and previous volume atomically in JSON (`state/*.json`) so restarts never
  re-spam completed alerts, and sends a health warning if the feed stalls or
  returns HTTP 403/429 blocks.
