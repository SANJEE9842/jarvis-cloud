import os
import json
import sqlite3
from datetime import datetime, timezone, timedelta
from xml.sax.saxutils import escape

import requests
from flask import Flask, request, jsonify
from twilio.rest import Client
from apscheduler.schedulers.background import BackgroundScheduler

app = Flask(__name__)

# ==========================================================
# 1. இங்கே உங்க API KEYS-ஐ போடுங்க (இது மட்டும் மாத்துனா போதும்)
# ==========================================================
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "YOUR_GEMINI_API_KEY").strip()

TWILIO_ACCOUNT_SID = os.environ.get("TWILIO_ACCOUNT_SID", "YOUR_TWILIO_SID").strip()
TWILIO_AUTH_TOKEN = os.environ.get("TWILIO_AUTH_TOKEN", "YOUR_TWILIO_AUTH_TOKEN").strip()
TWILIO_PHONE_NUMBER = os.environ.get("TWILIO_PHONE_NUMBER", "+1XXXXXXXXXX").strip()
TWILIO_WHATSAPP_NUMBER = os.environ.get("TWILIO_WHATSAPP_NUMBER", "whatsapp:+14155238886").strip()

DB_PATH = "jarvis.db"
IST = timezone(timedelta(hours=5, minutes=30))


# ==========================================================
# 2. DATABASE (Profile, Alarms, Chat Memory)
# ==========================================================
def get_db():
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS profile (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            name TEXT NOT NULL,
            phone TEXT NOT NULL,
            location TEXT NOT NULL,
            email TEXT NOT NULL,
            role TEXT NOT NULL,
            notes TEXT NOT NULL
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS alarms (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            alarm_time TEXT NOT NULL,
            mode TEXT NOT NULL,
            message TEXT NOT NULL,
            last_fired_date TEXT
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS chat_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)

    cur.execute("SELECT id FROM profile WHERE id = 1")
    if not cur.fetchone():
        cur.execute("""
            INSERT INTO profile (id, name, phone, location, email, role, notes)
            VALUES (1, ?, ?, ?, ?, ?, ?)
        """, (
            "Sanjeevan",
            "",
            "Coimbatore, Tamil Nadu",
            "ssanjeevan255@gmail.com",
            "B.Sc AI & ML Student, Web & Game Developer",
            "Alert me on my phone for important reminders and exams."
        ))

    conn.commit()
    conn.close()


def fetch_profile():
    conn = get_db()
    row = conn.execute("SELECT * FROM profile WHERE id = 1").fetchone()
    conn.close()
    return dict(row)


# ==========================================================
# 3. REAL PHONE CALL, SMS & WHATSAPP (TWILIO)
# ==========================================================
def get_twilio_client():
    if not TWILIO_ACCOUNT_SID or not TWILIO_AUTH_TOKEN or "YOUR_TWILIO" in TWILIO_ACCOUNT_SID:
        return None
    return Client(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)


def send_real_call(to_number, name, message):
    if not to_number.startswith("+"):
        return False, "Phone number must start with +91 (e.g., +919876543210)."
    client = get_twilio_client()
    if not client or "XXXX" in TWILIO_PHONE_NUMBER:
        return False, "Twilio SID, Auth Token, or Phone Number is not set in jarvis.py."

    try:
        safe_name = escape(name)
        safe_msg = escape(message)
        twiml = (
            f"<Response>"
            f'<Say voice="Polly.Brian">Hello {safe_name}. This is Jarvis, your personal A I assistant.</Say>'
            f'<Pause length="1"/>'
            f'<Say voice="Polly.Brian">{safe_msg}</Say>'
            f'<Pause length="1"/>'
            f'<Say voice="Polly.Brian">Standing by, {safe_name}.</Say>'
            f"</Response>"
        )
        call = client.calls.create(twiml=twiml, to=to_number, from_=TWILIO_PHONE_NUMBER)
        return True, f"Call ringing (SID: {call.sid})"
    except Exception as e:
        return False, str(e)


def send_real_sms(to_number, name, message):
    if not to_number.startswith("+"):
        return False, "Phone number must start with +91 (e.g., +919876543210)."
    client = get_twilio_client()
    if not client or "XXXX" in TWILIO_PHONE_NUMBER:
        return False, "Twilio credentials not set in jarvis.py."

    try:
        sms = client.messages.create(
            body=f"J.A.R.V.I.S. ALERT [{name}]: {message}",
            to=to_number,
            from_=TWILIO_PHONE_NUMBER
        )
        return True, f"SMS sent (SID: {sms.sid})"
    except Exception as e:
        return False, str(e)


def send_real_whatsapp(to_number, name, message):
    if not to_number.startswith("+"):
        return False, "Phone number must start with +91 (e.g., +919876543210)."
    client = get_twilio_client()
    if not client:
        return False, "Twilio credentials not set in jarvis.py."

    try:
        wa = client.messages.create(
            body=f"*J.A.R.V.I.S. PERSONAL AI*\nHello {name},\n\n{message}",
            to=f"whatsapp:{to_number}",
            from_=TWILIO_WHATSAPP_NUMBER
        )
        return True, f"WhatsApp sent (SID: {wa.sid})"
    except Exception as e:
        return False, str(e)


def dispatch_alert(mode, message):
  profile = fetch_profile()
  phone = profile["phone"].strip()
  name = profile["name"].strip() or "sanjeevan"

  results = []
  if mode in ("call", "all"):
    ok, info = send_real_call(phone, name, message)
    results.append(f"CALL: {'OK - ' if ok else 'ERR - '}{info}")
  if mode in ("sms", "all"):
    ok, info = send_telegram_message(
        f"J.A.R.V.I.S SMS ALERT ({name}): {message}"
    )
    results.append(f"SMS (Telegram): {'OK - ' if ok else 'ERR - '}{info}")
  if mode in ("whatsapp", "all"):
    ok, info = send_telegram_message(
        f"J.A.R.V.I.S WHATSAPP ALERT ({name}): {message}"
    )
    results.append(
        f"WHATSAPP (Telegram): {'OK - ' if ok else 'ERR - '}{info}"
    )
  return results
 


def dispatch_alert(mode, message):
  profile = fetch_profile()
  phone = profile["phone"].strip()
  name = profile["name"].strip() or "sanjeevan"

  results []
  if mode in ("call", "all"):
    ok, info = send_real_call(phone, name, message)
    results.append(f"CALL: {'OK - ' if ok else 'ERR - '}{info}")
  if mode in ("sms", "all"):
    ok, info = send_telegram_message(
        f"J.A.R.V.I.S SMS ALERT ({name}): {message}"
    )
    results.append(f"SMS (Telegram): {'OK - ' if ok else 'ERR - '}{info}")
  if mode in ("whatsapp", "all"):
    ok, info = send_telegram_message(
        f"J.A.R.V.I.S WHATSAPP ALERT ({name}): {message}"
    )
    results.append(f"WHATSAPP (Telegram): {'OK - ' if ok else 'ERR - '}{info}")
  return results


# ==========================================================
# 4. BACKGROUND ALARM SCHEDULER (IST)
# ==========================================================
def check_alarms_job():
    now_ist = datetime.now(IST)
    current_hhmm = now_ist.strftime("%H:%M")
    today_str = now_ist.strftime("%Y-%m-%d")

    conn = get_db()
    due_alarms = conn.execute(
        "SELECT * FROM alarms WHERE alarm_time = ? AND (last_fired_date IS NULL OR last_fired_date != ?)",
        (current_hhmm, today_str)
    ).fetchall()

    for alarm in due_alarms:
        conn.execute("UPDATE alarms SET last_fired_date = ? WHERE id = ?", (today_str, alarm["id"]))
        conn.commit()
        print(f"[JARVIS ALARM - {current_hhmm} IST] Mode={alarm['mode']} | Msg={alarm['message']}")
        res = dispatch_alert(alarm["mode"], alarm["message"])
        print("[DISPATCH RESULT]", res)

    conn.close()


# ==========================================================
# 5. COMPLETE HUD FRONTEND (HTML + CSS + JS EMBEDDED)
# ==========================================================
HTML_PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>J.A.R.V.I.S. // PERSONAL AI</title>
  <style>
    @import url('https://fonts.googleapis.com/css2?family=Orbitron:wght@500;700;900&family=Rajdhani:wght@400;600;700&display=swap');

    :root {
      --bg: #020810;
      --panel-bg: rgba(5, 20, 36, 0.82);
      --cyan: #00f0ff;
      --cyan-soft: rgba(0, 240, 255, 0.22);
      --amber: #ffb800;
      --danger: #ff2e55;
      --green: #00ff9d;
      --text: #d8f8ff;
      --muted: #6c9db0;
    }

    * { box-sizing: border-box; margin: 0; padding: 0; }

    body {
      background:
        radial-gradient(circle at 50% 15%, rgba(0, 140, 190, 0.2), transparent 60%),
        linear-gradient(rgba(0, 240, 255, 0.04) 1px, transparent 1px),
        linear-gradient(90deg, rgba(0, 240, 255, 0.04) 1px, transparent 1px),
        var(--bg);
      background-size: 100% 100%, 34px 34px, 34px 34px, 100% 100%;
      color: var(--text);
      font-family: 'Rajdhani', sans-serif;
      min-height: 100vh;
      padding: 14px;
    }

    .hud-wrapper {
      max-width: 1420px;
      margin: 0 auto;
      display: flex;
      flex-direction: column;
      gap: 14px;
    }

    .top-bar {
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 12px;
      padding: 12px 18px;
      background: var(--panel-bg);
      border: 1px solid var(--cyan-soft);
      border-top: 2px solid var(--cyan);
      border-radius: 6px;
    }

    .logo-block { display: flex; align-items: center; gap: 12px; }
    .pulse-dot {
      width: 12px; height: 12px; border-radius: 50%;
      background: var(--cyan); box-shadow: 0 0 12px var(--cyan);
      animation: blink 1.8s infinite;
    }
    .logo-block h1 { font-family: 'Orbitron', sans-serif; font-size: 1.3rem; letter-spacing: 3px; color: var(--cyan); }
    .logo-block h1 span { font-size: 0.72rem; color: var(--amber); }
    .logo-block .sub { font-size: 0.72rem; letter-spacing: 2px; color: var(--muted); }

    .telemetry-strip { display: flex; gap: 20px; flex-wrap: wrap; }
    .stat { display: flex; flex-direction: column; align-items: flex-end; }
    .stat .label { font-size: 0.65rem; letter-spacing: 1.5px; color: var(--muted); }
    .stat .val { font-family: 'Orbitron', sans-serif; font-size: 0.8rem; color: var(--cyan); }
    .stat .val.ok { color: var(--green); }
    .stat .val.warn { color: var(--amber); }

    .hud-main {
      display: grid;
      grid-template-columns: 315px 1fr 330px;
      gap: 14px;
      align-items: start;
    }
    @media (max-width: 1080px) { .hud-main { grid-template-columns: 1fr; } }

    .hud-panel {
      background: var(--panel-bg);
      border: 1px solid var(--cyan-soft);
      border-radius: 6px;
      padding: 16px;
      display: flex;
      flex-direction: column;
      gap: 10px;
    }

    .panel-title {
      font-family: 'Orbitron', sans-serif;
      font-size: 0.74rem;
      letter-spacing: 1.8px;
      color: var(--cyan);
      padding-bottom: 8px;
      border-bottom: 1px solid var(--cyan-soft);
      display: flex;
      justify-content: space-between;
      align-items: center;
    }

    .panel-subtitle {
      font-family: 'Orbitron', sans-serif;
      font-size: 0.66rem;
      letter-spacing: 1.5px;
      color: var(--muted);
      margin-top: 6px;
    }

    .reactor-area { display: flex; flex-direction: column; align-items: center; gap: 12px; padding: 8px 0; }
    .arc-reactor {
      position: relative; width: 190px; height: 190px;
      display: flex; align-items: center; justify-content: center;
      cursor: pointer; user-select: none;
    }
    .ring { position: absolute; border-radius: 50%; }
    .r1 { width: 190px; height: 190px; border: 2px dashed var(--cyan); animation: spin 16s linear infinite; box-shadow: 0 0 24px rgba(0, 240, 255, 0.2); }
    .r2 { width: 158px; height: 158px; border: 3px solid transparent; border-top-color: var(--cyan); border-bottom-color: var(--cyan); animation: spin-rev 7s linear infinite; }
    .r3 { width: 126px; height: 126px; border: 1px solid var(--amber); animation: spin 4s linear infinite; }

    .core-glow {
      width: 100px; height: 100px; border-radius: 50%;
      background: radial-gradient(circle, rgba(0, 240, 255, 0.45), rgba(2, 18, 34, 0.95));
      border: 2px solid var(--cyan); box-shadow: 0 0 25px rgba(0, 240, 255, 0.45);
      display: flex; flex-direction: column; align-items: center; justify-content: center;
      transition: transform 0.2s, box-shadow 0.2s;
    }
    .core-glow span { font-family: 'Orbitron', sans-serif; font-size: 0.72rem; color: #fff; }
    .core-glow small { font-size: 0.58rem; color: var(--cyan); letter-spacing: 1px; }
    .arc-reactor.listening .core-glow { transform: scale(1.08); box-shadow: 0 0 42px var(--cyan); }

    .waveform { display: flex; align-items: center; gap: 5px; height: 26px; }
    .waveform span { width: 4px; height: 6px; background: var(--cyan); border-radius: 3px; opacity: 0.45; }
    .waveform.active span { opacity: 1; animation: wave 0.65s ease-in-out infinite alternate; }
    .waveform.active span:nth-child(odd) { animation-delay: 0.15s; }
    .waveform.active span:nth-child(3n) { animation-delay: 0.3s; }

    .chat-feed {
      height: 320px; overflow-y: auto;
      background: rgba(1, 10, 18, 0.85);
      border: 1px solid var(--cyan-soft); border-radius: 6px;
      padding: 12px; display: flex; flex-direction: column; gap: 10px;
    }
    .bubble { padding: 9px 12px; border-radius: 6px; font-size: 0.96rem; line-height: 1.4; max-width: 88%; }
    .bubble.jarvis { align-self: flex-start; background: rgba(0, 240, 255, 0.1); border-left: 3px solid var(--cyan); }
    .bubble.user { align-self: flex-end; background: rgba(255, 255, 255, 0.08); border-right: 3px solid var(--amber); }
    .bubble.alert { align-self: center; font-size: 0.84rem; color: var(--amber); background: rgba(255, 184, 0, 0.1); border: 1px solid rgba(255, 184, 0, 0.35); }

    .field { display: flex; flex-direction: column; gap: 4px; }
    label { font-size: 0.7rem; letter-spacing: 1.2px; color: var(--muted); font-weight: 600; }
    input, select, textarea {
      background: rgba(1, 12, 22, 0.92); border: 1px solid var(--cyan-soft);
      border-radius: 4px; padding: 8px 10px; color: var(--text);
      font-family: 'Rajdhani', sans-serif; font-size: 0.95rem; outline: none;
    }
    input:focus, select:focus, textarea:focus { border-color: var(--cyan); }
    .mini-select { padding: 3px 6px; font-size: 0.75rem; }

    .cmd-bar { display: flex; gap: 8px; }
    .cmd-bar input { flex: 1; }
    .btn-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 6px; }

    .hud-btn {
      font-family: 'Orbitron', sans-serif; font-size: 0.66rem; letter-spacing: 1px;
      padding: 9px 8px; border-radius: 4px; border: none; cursor: pointer; font-weight: 700;
    }
    .hud-btn.primary { background: var(--cyan); color: #02121e; }
    .hud-btn.outline { background: transparent; color: var(--cyan); border: 1px solid var(--cyan); }
    .full { width: 100%; }

    .alarm-list { list-style: none; display: flex; flex-direction: column; gap: 7px; max-height: 170px; overflow-y: auto; }
    .alarm-item {
      display: flex; justify-content: space-between; align-items: center; gap: 8px;
      padding: 8px 10px; background: rgba(1, 12, 22, 0.85);
      border: 1px solid var(--cyan-soft); border-radius: 4px; font-size: 0.88rem;
    }
    .alarm-item button {
      background: transparent; border: 1px solid var(--danger); color: var(--danger);
      padding: 2px 7px; border-radius: 3px; cursor: pointer; font-size: 0.72rem;
    }

    .sys-log {
      height: 150px; overflow-y: auto;
      background: rgba(0, 8, 15, 0.9); border: 1px solid var(--cyan-soft);
      border-radius: 4px; padding: 8px; font-family: Consolas, monospace;
      font-size: 0.74rem; color: #7eeeff; display: flex; flex-direction: column; gap: 4px;
    }

    @keyframes spin { to { transform: rotate(360deg); } }
    @keyframes spin-rev { to { transform: rotate(-360deg); } }
    @keyframes blink { 50% { opacity: 0.3; } }
    @keyframes wave { from { height: 6px; } to { height: 26px; } }
  </style>
</head>
<body>
  <div class="hud-wrapper">
    <header class="top-bar">
      <div class="logo-block">
        <div class="pulse-dot"></div>
        <div>
          <h1>J.A.R.V.I.S. <span>SINGLE-FILE EDITION</span></h1>
          <p class="sub">PERSONAL AI & REAL PHONE UPLINK</p>
        </div>
      </div>

      <div class="telemetry-strip">
        <div class="stat"><span class="label">AI BRAIN</span><span id="ai-status" class="val warn">CHECKING...</span></div>
        <div class="stat"><span class="label">TELECOM</span><span id="phone-status" class="val warn">CHECKING...</span></div>
        <div class="stat"><span class="label">IST TIME</span><span id="hud-clock" class="val">--:--:--</span></div>
      </div>
    </header>

    <main class="hud-main">
      <!-- Left: Personal Profile -->
      <section class="hud-panel">
        <div class="panel-title">01 // OWNER DOSSIER</div>
        <div class="field"><label>YOUR NAME</label><input type="text" id="prof-name" /></div>
        <div class="field"><label>PERSONAL PHONE (+91)</label><input type="tel" id="prof-phone" placeholder="+919876543210" /></div>
        <div class="field"><label>LOCATION</label><input type="text" id="prof-location" /></div>
        <div class="field"><label>EMAIL</label><input type="email" id="prof-email" /></div>
        <div class="field"><label>ROLE / FOCUS</label><input type="text" id="prof-role" /></div>
        <div class="field"><label>MEMORY NOTES</label><textarea id="prof-notes" rows="2"></textarea></div>
        <button id="save-profile-btn" class="hud-btn primary full">SAVE PROFILE</button>

        <div class="panel-subtitle">INSTANT PHONE TESTS</div>
        <div class="btn-grid">
          <button id="test-call-btn" class="hud-btn outline">CALL ME</button>
          <button id="test-sms-btn" class="hud-btn outline">SMS ME</button>
          <button id="test-wa-btn" class="hud-btn outline">WHATSAPP</button>
        </div>
      </section>

      <!-- Center: Voice Core & Chat -->
      <section class="hud-panel">
        <div class="panel-title">
          <span>02 // NEURAL VOICE CORE</span>
          <select id="voice-lang" class="mini-select">
            <option value="en-IN">Mic: English (IN)</option>
            <option value="ta-IN">Mic: தமிழ் (Tamil)</option>
            <option value="en-US">Mic: English (US)</option>
          </select>
        </div>

        <div class="reactor-area">
          <div id="reactor" class="arc-reactor" title="Click to talk">
            <div class="ring r1"></div><div class="ring r2"></div><div class="ring r3"></div>
            <div class="core-glow"><span id="core-state">ONLINE</span><small>TAP TO SPEAK</small></div>
          </div>
          <div id="waveform" class="waveform">
            <span></span><span></span><span></span><span></span><span></span>
            <span></span><span></span><span></span><span></span><span></span>
          </div>
        </div>

        <div id="chat-feed" class="chat-feed"></div>

        <form id="cmd-form" class="cmd-bar">
          <input type="text" id="cmd-input" placeholder='Type or talk: "Call me now", "SMS me reminder", "Set alarm 07:00"...' autocomplete="off" />
          <button type="submit" class="hud-btn primary">SEND</button>
        </form>
      </section>

      <!-- Right: Alarms -->
      <section class="hud-panel">
        <div class="panel-title">03 // AUTO ALARM DISPATCH (IST)</div>
        <form id="alarm-form">
          <div class="field"><label>TIME (24H IST)</label><input type="time" id="alarm-time" required /></div>
          <div class="field" style="margin-top:8px;">
            <label>ALERT CHANNEL</label>
            <select id="alarm-mode">
              <option value="call">Real Phone Call</option>
              <option value="sms">Real SMS</option>
              <option value="whatsapp">Real WhatsApp</option>
              <option value="all">ALL (Call + SMS + WhatsApp)</option>
            </select>
          </div>
          <div class="field" style="margin-top:8px;"><label>MESSAGE</label><input type="text" id="alarm-msg" placeholder="Time to study for exams." required /></div>
          <button type="submit" class="hud-btn primary full" style="margin-top:10px;">SET ALARM</button>
        </form>

        <div class="panel-subtitle">ACTIVE ALARMS</div>
        <ul id="alarm-list" class="alarm-list"></ul>

        <div class="panel-subtitle">SYSTEM LOG</div>
        <div id="sys-log" class="sys-log"></div>
      </section>
    </main>
  </div>

  <script>
    const reactor = document.getElementById("reactor");
    const coreState = document.getElementById("core-state");
    const waveform = document.getElementById("waveform");
    const chatFeed = document.getElementById("chat-feed");
    const sysLog = document.getElementById("sys-log");
    const cmdForm = document.getElementById("cmd-form");
    const cmdInput = document.getElementById("cmd-input");
    const voiceLang = document.getElementById("voice-lang");

    const aiStatusEl = document.getElementById("ai-status");
    const phoneStatusEl = document.getElementById("phone-status");
    const hudClockEl = document.getElementById("hud-clock");

    const profName = document.getElementById("prof-name");
    const profPhone = document.getElementById("prof-phone");
    const profLocation = document.getElementById("prof-location");
    const profEmail = document.getElementById("prof-email");
    const profRole = document.getElementById("prof-role");
    const profNotes = document.getElementById("prof-notes");

    const alarmForm = document.getElementById("alarm-form");
    const alarmTimeInput = document.getElementById("alarm-time");
    const alarmModeInput = document.getElementById("alarm-mode");
    const alarmMsgInput = document.getElementById("alarm-msg");
    const alarmListEl = document.getElementById("alarm-list");

    function logSystem(msg) {
      const line = document.createElement("div");
      line.textContent = `[${new Date().toLocaleTimeString("en-GB")}] ${msg}`;
      sysLog.appendChild(line);
      sysLog.scrollTop = sysLog.scrollHeight;
    }

    function addChat(role, text) {
      const div = document.createElement("div");
      div.className = `bubble ${role}`;
      div.textContent = text;
      chatFeed.appendChild(div);
      chatFeed.scrollTop = chatFeed.scrollHeight;
    }

    function speak(text) {
      addChat("jarvis", text);
      if (!("speechSynthesis" in window)) return;
      window.speechSynthesis.cancel();
      const utter = new SpeechSynthesisUtterance(text);
      const voices = window.speechSynthesis.getVoices();
      const preferred = voices.find(v => /Google UK English Male|Daniel|Brian|Rishi/i.test(v.name));
      if (preferred) utter.voice = preferred;
      utter.rate = 1.02;
      utter.pitch = 0.92;
      utter.onstart = () => { coreState.textContent = "SPEAKING"; waveform.classList.add("active"); };
      utter.onend = () => { coreState.textContent = "ONLINE"; waveform.classList.remove("active"); };
      window.speechSynthesis.speak(utter);
    }

    async function loadProfile() {
      const p = await (await fetch("/api/profile")).json();
      profName.value = p.name || "";
      profPhone.value = p.phone || "";
      profLocation.value = p.location || "";
      profEmail.value = p.email || "";
      profRole.value = p.role || "";
      profNotes.value = p.notes || "";
      addChat("jarvis", `Welcome back, ${p.name || "Sanjeevan"}. Single-file JARVIS core online.`);
    }

    document.getElementById("save-profile-btn").addEventListener("click", async () => {
      const payload = {
        name: profName.value.trim(),
        phone: profPhone.value.trim(),
        location: profLocation.value.trim(),
        email: profEmail.value.trim(),
        role: profRole.value.trim(),
        notes: profNotes.value.trim()
      };
      const res = await fetch("/api/profile", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
      });
      if (res.ok) {
        logSystem(`Profile saved for ${payload.name} (${payload.phone})`);
        speak(`Profile synced, ${payload.name}.`);
      }
    });

    async function testChannel(channel, message) {
      const phone = profPhone.value.trim();
      const name = profName.value.trim() || "Sanjeevan";
      if (!phone) {
        speak("Enter your +91 phone number on the left and click Save Profile first.");
        return;
      }
      logSystem(`Triggering ${channel.toUpperCase()} to ${phone}...`);
      addChat("alert", `Sending ${channel.toUpperCase()} to ${phone}...`);

      const res = await fetch(`/api/notify/${channel}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ to: phone, name, message })
      });
      const data = await res.json();
      if (data.ok) {
        logSystem(`${channel.toUpperCase()} OK: ${data.info}`);
        addChat("alert", `${channel.toUpperCase()} sent successfully!`);
      } else {
        logSystem(`${channel.toUpperCase()} ERR: ${data.info || data.error}`);
        addChat("alert", `Error: ${data.info || data.error}`);
      }
    }

    document.getElementById("test-call-btn").onclick = () => testChannel("call", "Live test call from your personal Jarvis AI.");
    document.getElementById("test-sms-btn").onclick = () => testChannel("sms", "Live test SMS from your personal Jarvis AI.");
    document.getElementById("test-wa-btn").onclick = () => testChannel("whatsapp", "Live WhatsApp test from your personal Jarvis AI.");

    async function loadAlarms() {
      const list = await (await fetch("/api/alarms")).json();
      alarmListEl.innerHTML = "";
      if (!list.length) {
        alarmListEl.innerHTML = `<li class="alarm-item">No active alarms.</li>`;
        return;
      }
      list.forEach(a => {
        const li = document.createElement("li");
        li.className = "alarm-item";
        const info = document.createElement("div");
        info.innerHTML = `<strong>${a.alarm_time} IST [${a.mode.toUpperCase()}]</strong><br/>`;
        const span = document.createElement("span");
        span.textContent = a.message;
        info.appendChild(span);

        const del = document.createElement("button");
        del.textContent = "DEL";
        del.onclick = async () => {
          await fetch(`/api/alarms/${a.id}`, { method: "DELETE" });
          loadAlarms();
        };
        li.append(info, del);
        alarmListEl.appendChild(li);
      });
    }

    alarmForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const res = await fetch("/api/alarms", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          alarm_time: alarmTimeInput.value,
          mode: alarmModeInput.value,
          message: alarmMsgInput.value.trim()
        })
      });
      if (res.ok) {
        logSystem(`Alarm set: ${alarmTimeInput.value} IST [${alarmModeInput.value.toUpperCase()}]`);
        speak(`Alarm locked for ${alarmTimeInput.value}.`);
        alarmMsgInput.value = "";
        loadAlarms();
      }
    });

    async function sendToJarvis(text) {
      const msg = text.trim();
      if (!msg) return;
      addChat("user", msg);
      coreState.textContent = "THINKING";

      try {
        const res = await fetch("/api/chat", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ message: msg })
        });
        const data = await res.json();
        speak(data.reply);
        if (data.action_log && data.action_log.length) {
          data.action_log.forEach(item => { logSystem(item); addChat("alert", item); });
          if (data.action === "alarm") loadAlarms();
        }
      } catch (err) {
        logSystem(`ERR: ${err.message}`);
        coreState.textContent = "OFFLINE";
      }
    }

    cmdForm.addEventListener("submit", (e) => {
      e.preventDefault();
      sendToJarvis(cmdInput.value);
      cmdInput.value = "";
    });

    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    let recognition = null;
    if (SpeechRecognition) {
      recognition = new SpeechRecognition();
      recognition.interimResults = false;
      recognition.onstart = () => { reactor.classList.add("listening"); waveform.classList.add("active"); coreState.textContent = "LISTENING"; };
      recognition.onresult = (e) => sendToJarvis(e.results[0][0].transcript);
      recognition.onerror = (e) => logSystem(`Mic error: ${e.error}`);
      recognition.onend = () => { reactor.classList.remove("listening"); waveform.classList.remove("active"); coreState.textContent = "ONLINE"; };
    }

    reactor.addEventListener("click", () => {
      if (!recognition) { speak("Use Google Chrome or Edge for voice commands."); return; }
      recognition.lang = voiceLang.value;
      recognition.start();
    });

    async function refreshStatus() {
      const s = await (await fetch("/api/status")).json();
      aiStatusEl.textContent = s.ai_ready ? "GEMINI ONLINE" : "ADD API KEY";
      aiStatusEl.className = `val ${s.ai_ready ? "ok" : "warn"}`;
      phoneStatusEl.textContent = s.phone_ready ? "TWILIO LIVE" : "ADD TWILIO";
      phoneStatusEl.className = `val ${s.phone_ready ? "ok" : "warn"}`;
    }

    setInterval(() => {
      hudClockEl.textContent = new Date().toLocaleTimeString("en-IN", { timeZone: "Asia/Kolkata", hour12: false }) + " IST";
    }, 1000);

    refreshStatus();
    loadProfile();
    loadAlarms();
    logSystem("JARVIS Single-File Core Initialized.");
  </script>
</body>
</html>"""


# ==========================================================
# 6. FLASK API ROUTES
# ==========================================================
@app.route("/")
def index():
    return HTML_PAGE


@app.route("/api/status", methods=["GET"])
def api_status():
    ai_ok = bool(GEMINI_API_KEY and "YOUR_GEMINI" not in GEMINI_API_KEY)
    phone_ok = get_twilio_client() is not None and "XXXX" not in TWILIO_PHONE_NUMBER
    return jsonify({"ai_ready": ai_ok, "phone_ready": phone_ok})


@app.route("/api/profile", methods=["GET", "POST"])
def api_profile():
    if request.method == "GET":
        return jsonify(fetch_profile())
    data = request.get_json() or {}
    conn = get_db()
    conn.execute("""
        UPDATE profile SET name=?, phone=?, location=?, email=?, role=?, notes=? WHERE id=1
    """, (
        (data.get("name") or "Sanjeevan").strip(),
        (data.get("phone") or "").strip(),
        (data.get("location") or "").strip(),
        (data.get("email") or "").strip(),
        (data.get("role") or "").strip(),
        (data.get("notes") or "").strip()
    ))
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@app.route("/api/alarms", methods=["GET", "POST"])
def api_alarms():
    conn = get_db()
    if request.method == "GET":
        rows = conn.execute("SELECT * FROM alarms ORDER BY alarm_time ASC").fetchall()
        conn.close()
        return jsonify([dict(r) for r in rows])

    data = request.get_json() or {}
    conn.execute(
        "INSERT INTO alarms (alarm_time, mode, message, last_fired_date) VALUES (?, ?, ?, NULL)",
        ((data.get("alarm_time") or "").strip(), (data.get("mode") or "call").strip(), (data.get("message") or "Reminder").strip())
    )
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@app.route("/api/alarms/<int:alarm_id>", methods=["DELETE"])
def delete_alarm(alarm_id):
    conn = get_db()
    conn.execute("DELETE FROM alarms WHERE id = ?", (alarm_id,))
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@app.route("/api/notify/<channel>", methods=["POST"])
def api_notify(channel):
    data = request.get_json() or {}
    profile = fetch_profile()
    to_number = (data.get("to") or profile["phone"]).strip()
    name = (data.get("name") or profile["name"] or "Sanjeevan").strip()
    message = (data.get("message") or f"Alert for {name}.").strip()

    if channel == "call":
        ok, info = send_real_call(to_number, name, message)
    elif channel == "sms":
        ok, info = send_real_sms(to_number, name, message)
    elif channel == "whatsapp":
        ok, info = send_real_whatsapp(to_number, name, message)
    else:
        return jsonify({"ok": False, "error": "Invalid channel"}), 400

    return jsonify({"ok": ok, "info": info}), (200 if ok else 400)


@app.route("/api/chat", methods=["POST"])
def api_chat():
    data = request.get_json() or {}
    user_msg = (data.get("message") or "").strip()
    if not user_msg:
        return jsonify({"reply": "Waiting for your command."})

    profile = fetch_profile()
    name = profile["name"] or "Sanjeevan"

    conn = get_db()
    recent = conn.execute("SELECT role, content FROM chat_history ORDER BY id DESC LIMIT 10").fetchall()
    conn.close()
    recent_list = list(reversed([dict(r) for r in recent]))

    def save_msg(role, text):
        c = get_db()
        c.execute("INSERT INTO chat_history (role, content, created_at) VALUES (?, ?, ?)", (role, text, datetime.now(IST).isoformat()))
        c.commit()
        c.close()

    save_msg("user", user_msg)

    if not GEMINI_API_KEY or "YOUR_GEMINI" in GEMINI_API_KEY:
        reply = f"Hello {name}. Paste your Gemini API key at the top of jarvis.py to activate my AI brain."
        save_msg("model", reply)
        return jsonify({"reply": reply, "action": "none", "action_log": []})

    now_ist = datetime.now(IST).strftime("%Y-%m-%d %H:%M IST (%A)")
    system_prompt = f"""
You are J.A.R.V.I.S., a loyal Iron-Man style personal AI assistant built exclusively for {name}.
Current Time: {now_ist}
Owner Dossier: Name={name}, Phone={profile['phone']}, Location={profile['location']}, Email={profile['email']}, Role={profile['role']}, Notes={profile['notes']}.
Reply in 1-3 crisp sentences (Tanglish/English if spoken in Tamil, British JARVIS English if English).
Respond ONLY in valid JSON:
{{
  "reply": "Spoken response",
  "action": "none" | "call" | "sms" | "whatsapp" | "alarm",
  "action_mode": "call" | "sms" | "whatsapp" | "all",
  "action_message": "Message to deliver",
  "alarm_time": "HH:MM in 24h IST if action is alarm else empty string"
}}
"""

    contents = [{"role": ("user" if r["role"] == "user" else "model"), "parts": [{"text": r["content"]}]} for r in recent_list]
    contents.append({"role": "user", "parts": [{"text": user_msg}]})

    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent?key={GEMINI_API_KEY}"
    payload = {
        "system_instruction": {"parts": [{"text": system_prompt}]},
        "contents": contents,
        "generationConfig": {"responseMimeType": "application/json"}
    }

    try:
        res = requests.post(url, json=payload, timeout=25)
        res.raise_for_status()
        parsed = json.loads(res.json()["candidates"][0]["content"]["parts"][0]["text"])

        reply = parsed.get("reply", f"Understood, {name}.")
        action = parsed.get("action", "none")
        action_mode = parsed.get("action_mode", "call")
        action_msg = parsed.get("action_message", user_msg)
        alarm_time = parsed.get("alarm_time", "")

        action_log = []
        if action in ("call", "sms", "whatsapp"):
            action_log = dispatch_alert(action, action_msg)
        elif action == "alarm" and len(alarm_time) == 5 and ":" in alarm_time:
            c = get_db()
            c.execute("INSERT INTO alarms (alarm_time, mode, message, last_fired_date) VALUES (?, ?, ?, NULL)", (alarm_time, action_mode, action_msg))
            c.commit()
            c.close()
            action_log = [f"ALARM LOCKED: {alarm_time} IST [{action_mode.upper()}]"]

        save_msg("model", reply)
        return jsonify({"reply": reply, "action": action, "action_log": action_log})
    except Exception as e:
        return jsonify({"reply": f"Core error, {name}: {str(e)}", "action": "none", "action_log": []}), 500


# ==========================================================
# 7. START SERVER & SCHEDULER
# ==========================================================
init_db()
scheduler = BackgroundScheduler(timezone=IST)
scheduler.add_job(check_alarms_job, "interval", seconds=15, id="jarvis_alarm_job", replace_existing=True)

if not app.debug or os.environ.get("WERKZEUG_RUN_MAIN") == "true":
    scheduler.start()

if __name__ == "__main__":
    print("\n>>> J.A.R.V.I.S. ONLINE! Open in Chrome: http://127.0.0.1:5000 <<<\n")
    app.run(host="0.0.0.0", port=5000, debug=True)
    def send_telegram_message(message: str):
  bot_token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
  chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()

  if not bot_token or not chat_id:
    return False, "TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID is missing."

  url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
  payload = {"chat_id": chat_id, "text": message}

  try:
    res = requests.post(url, json=payload, timeout=10)
    data = res.json()
    if res.status_code == 200 and data.get("ok"):
      return True, "Telegram message sent!"
    return False, data.get("description", f"HTTP {res.status_code}")
  except Exception as e:
    return False, str(e)