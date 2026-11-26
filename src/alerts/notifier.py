# src/alerts/notifier.py
import requests
import os

# Set these environment variables or replace with your own
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "YOUR_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "YOUR_CHAT_ID")

def send_telegram(message: str):
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {"chat_id": TELEGRAM_CHAT_ID, "text": message, "parse_mode": "HTML"}
    try:
        requests.post(url, json=payload, timeout=5)
    except Exception as e:
        print(f"Telegram error: {e}")

def send_alert(stock: str, predicted_return: float, confidence: float):
    if abs(predicted_return) > 3 and confidence > 0.7:
        direction = "🚀 BUY" if predicted_return > 0 else "📉 SELL"
        msg = f"<b>{direction} Alert for {stock}</b>\nPredicted Return: {predicted_return:+.2f}%\nConfidence: {confidence:.0%}"
        send_telegram(msg)