import os
from urllib.parse import quote
from flask import Flask, jsonify, render_template_string, request
import requests

try:
  from google import genai
except ImportError:
  genai = None

app = Flask(__name__)

# ==========================================
# 1. DEFAULT PROFILE & LINK BUILDERS
# ==========================================
DEFAULT_PHONE = os.environ.get("JARVIS_PHONE", "919842000000").strip()
DEFAULT_NAME = os.environ.get("JARVIS_NAME", "Sanjeevan").strip()


def normalize_phone_e164(phone: str) -> str:
  digits = "".join(ch for ch in (phone or "") if ch.isdigit())
  if not digits:
    digits = "".join(ch for ch in DEFAULT_PHONE if ch.isdigit())
  if len(digits) == 10:
    digits = f"91{digits}"
  return digits


def build_links(phone: str, text: str):
  clean_num = normalize_phone_e164(phone)
  encoded_text = quote(text.strip())
  whatsapp_link = (
      f"https://wa.me/{clean_num}?text={encoded_text}"
      if clean_num
      else f"https://wa.me/?text={encoded_text}"
  )
  sms_link = (
      f"sms:+{clean_num}?body={encoded_text}"
      if clean_num
      else f"sms:?body={encoded_text}"
  )
  return whatsapp_link, sms_link


# ==========================================
# 2. TELEGRAM NOTIFICATION DISPATCHER
# ==========================================
def send_telegram_notification(
    category: str, recipient_name: str, phone: str, message: str
):
  bot_token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
  chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()

  if not bot_token or not chat_id:
    return False, "TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID missing in Render env."

  wa_link, sms_link = build_links(phone, message)
  formatted_text = (
      f"🔔 J.A.R.V.I.S [{category.upper()}] ALERT\n"
      f"👤 To: {recipient_name} (+{normalize_phone_e164(phone)})\n"
      f"💬 Message: {message}\n\n"
      f"🟢 WhatsApp Link: {wa_link}\n"
      f"🔵 SMS Link: {sms_link}"
  )

  url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
  payload = {
      "chat_id": chat_id,
      "text": formatted_text,
      "disable_web_page_preview": False,
  }

  try:
    res = requests.post(url, json=payload, timeout=12)
    data = res.json()
    if res.status_code == 200 and data.get("ok"):
      return True, "Delivered via Telegram with WhatsApp & SMS links."
    return False, data.get("description", f"Telegram HTTP {res.status_code}")
  except Exception as e:
    return False, f"Telegram request error: {e}"


# ==========================================
# 3. OPTIONAL VOICE CALL HOOK (EXTENSIBLE)
# ==========================================
def send_real_call(phone: str, name: str, message: str):
  # Plug in Oneway / Vonage / Plivo here when needed
  clean_num = normalize_phone_e164(phone)
  if not clean_num:
    return False, "Phone number missing for call."
  return (
      True,
      f"Call hook ready for +{clean_num} ({name}): {message[:40]}",
  )


# ==========================================
# 4. GEMINI AI BRAIN
# ==========================================
def ask_gemini(prompt: str) -> str:
  api_key = os.environ.get("GEMINI_API_KEY", "").strip()
  if not api_key:
    return (
        "GEMINI_API_KEY Render Environment-ல செட் பண்ணல Bro. சேர்த்ததும் AI"
        " பதில் வரும்."
    )

  model_name = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash").strip()
  system_instruction = (
      "You are JARVIS, a sharp, helpful personal assistant for Sanjeevan. "
      "Keep answers clear, concise, and practical."
  )

  if genai is not None:
    try:
      client = genai.Client(api_key=api_key)
      response = client.models.generate_content(
          model=model_name,
          contents=prompt,
          config={"system_instruction": system_instruction},
      )
      if getattr(response, "text", None):
        return response.text.strip()
    except Exception:
      pass

  # Fallback REST call if SDK version differs
  url = (
      f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}"
  )
  body = {
      "system_instruction": {"parts": [{"text": system_instruction}]},
      "contents": [{"parts": [{"text": prompt}]}],
  }
  try:
    r = requests.post(url, json=body, timeout=20)
    data = r.json()
    parts = (
        data.get("candidates", [{}])[0].get("content", {}).get("parts", [])
    )
    texts = [p.get("text", "") for p in parts if p.get("text")]
    return "\n".join(texts).strip() or "No text returned by Gemini."
  except Exception as e:
    return f"Gemini error: {e}"


# ==========================================
# 5. WEB UI & API ROUTES
# ==========================================
HTML_PAGE = """
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>J.A.R.V.I.S Control Center</title>
  <style>
    body { font-family: Arial, sans-serif; background: #0b1020; color: #e5e7eb; margin: 0; padding: 24px; }
    .container { max-width: 760px; margin: auto; background: #111827; padding: 24px; border-radius: 14px; border: 1px solid #1f2937; }
    h1 { margin-top: 0; color: #38bdf8; }
    label { display: block; margin-top: 12px; font-size: 14px; color: #9ca3af; }
    input, textarea, select { width: 100%; box-sizing: border-box; margin-top: 6px; padding: 10px 12px; border-radius: 8px; border: 1px solid #374151; background: #0f172a; color: #fff; font-size: 14px; }
    .row { display: flex; gap: 10px; flex-wrap: wrap; margin-top: 14px; }
    button { padding: 10px 16px; border: none; border-radius: 8px; cursor: pointer; font-weight: bold; font-size: 14px; }
    .btn-blue { background: #0284c7; color: #fff; }
    .btn-green { background: #16a34a; color: #fff; }
    .btn-slate { background: #334155; color: #fff; }
    .link-box { margin-top: 16px; padding: 14px; background: #0f172a; border-radius: 10px; border: 1px solid #1e293b; }
    .link-box a { display: inline-block; margin-right: 14px; margin-top: 8px; color: #4ade80; font-weight: bold; text-decoration: none; }
    .output { margin-top: 16px; padding: 14px; background: #020617; border-radius: 10px; white-space: pre-wrap; border: 1px solid #1e293b; min-height: 60px; }
  </style>
</head>
<body>
  <div class="container">
    <h1>J.A.R.V.I.S Cloud</h1>

    <label>Phone Number (with or without 91)</label>
    <input id="phone" value="{{ default_phone }}" placeholder="9198XXXXXXXX" />

    <label>Recipient Name</label>
    <input id="name" value="{{ default_name }}" placeholder="Sanjeevan" />

    <label>Notification / Message / Prompt</label>
    <textarea id="message" rows="3" placeholder="Type your alert, message, or AI question..."></textarea>

    <label>Notification Type</label>
    <select id="category">
      <option value="NOTIFICATION">General Notification</option>
      <option value="WHATSAPP">WhatsApp Alert</option>
      <option value="SMS">SMS Alert</option>
      <option value="CALL">Call Alert</option>
    </select>

    <div class="row">
      <button class="btn-green" onclick="sendNotify()">Send Notification & Generate Links</button>
      <button class="btn-slate" onclick="refreshLinksOnly()">Update WhatsApp & SMS Links</button>
      <button class="btn-blue" onclick="askAI()">Ask JARVIS AI</button>
    </div>

    <div class="link-box">
      <strong>Direct Action Links:</strong><br />
      <a id="waLink" href="#" target="_blank">Open WhatsApp Link</a>
      <a id="smsLink" href="#">Open SMS Link</a>
    </div>

    <div id="output" class="output">Ready, Bro.</div>
  </div>

  <script>
    async function refreshLinksOnly() {
      const phone = document.getElementById("phone").value;
      const text = document.getElementById("message").value || "Hello from J.A.R.V.I.S";
      const res = await fetch("/api/links", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ phone, text })
      });
      const data = await res.json();
      document.getElementById("waLink").href = data.whatsapp_link;
      document.getElementById("smsLink").href = data.sms_link;
      document.getElementById("output").textContent =
        "WhatsApp Link: " + data.whatsapp_link + "\\nSMS Link: " + data.sms_link;
    }

    async function sendNotify() {
      const phone = document.getElementById("phone").value;
      const name = document.getElementById("name").value;
      const message = document.getElementById("message").value || "Alert from J.A.R.V.I.S";
      const category = document.getElementById("category").value;
      document.getElementById("output").textContent = "Dispatching notification...";
      const res = await fetch("/api/notify", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ phone, name, message, category })
      });
      const data = await res.json();
      document.getElementById("waLink").href = data.whatsapp_link;
      document.getElementById("smsLink").href = data.sms_link;
      document.getElementById("output").textContent = JSON.stringify(data, null, 2);
    }

    async function askAI() {
      const prompt = document.getElementById("message").value.trim();
      if (!prompt) {
        document.getElementById("output").textContent = "Please type a question first.";
        return;
      }
      document.getElementById("output").textContent = "Thinking...";
      const res = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ prompt })
      });
      const data = await res.json();
      document.getElementById("output").textContent = data.reply;
    }

    refreshLinksOnly();
  </script>
</body>
</html>
"""


@app.route("/", methods=["GET"])
def home():
  return render_template_string(
      HTML_PAGE, default_phone=DEFAULT_PHONE, default_name=DEFAULT_NAME
  )


@app.route("/health", methods=["GET"])
def health():
  return jsonify({"status": "ok", "service": "jarvis-cloud"})


@app.route("/api/links", methods=["POST"])
def api_links():
  data = request.get_json(silent=True) or {}
  phone = data.get("phone", DEFAULT_PHONE)
  text = data.get("text", "Hello from J.A.R.V.I.S")
  wa_link, sms_link = build_links(phone, text)
  return jsonify({
      "whatsapp_link": wa_link,
      "sms_link": sms_link,
      "normalized_phone": normalize_phone_e164(phone),
  })


@app.route("/api/notify", methods=["POST"])
def api_notify():
  data = request.get_json(silent=True) or {}
  phone = data.get("phone", DEFAULT_PHONE)
  name = data.get("name", DEFAULT_NAME) or DEFAULT_NAME
  message = (data.get("message") or "Notification from J.A.R.V.I.S").strip()
  category = (data.get("category") or "NOTIFICATION").strip().upper()

  wa_link, sms_link = build_links(phone, message)
  tg_ok, tg_info = send_telegram_notification(category, name, phone, message)

  call_status = None
  if category == "CALL":
    c_ok, c_info = send_real_call(phone, name, message)
    call_status = {"ok": c_ok, "info": c_info}

  return jsonify({
      "category": category,
      "telegram": {"ok": tg_ok, "info": tg_info},
      "call": call_status,
      "whatsapp_link": wa_link,
      "sms_link": sms_link,
  })


@app.route("/api/chat", methods=["POST"])
def api_chat():
  data = request.get_json(silent=True) or {}
  prompt = (data.get("prompt") or "").strip()
  if not prompt:
    return jsonify({"reply": "Prompt empty-ஆ இருக்கு Bro."}), 400
  return jsonify({"reply": ask_gemini(prompt)})


if __name__ == "__main__":
  port = int(os.environ.get("PORT", "5000"))
  app.run(host="0.0.0.0", port=port)