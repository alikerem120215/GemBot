import os
import sys
import platform
import subprocess
import datetime
import threading
import time
from flask import Flask, render_template_string, jsonify, request

# İşletim sistemine göre ekran görüntüsü kütüphanesini içe aktaralım
try:
    import pyautogui
except ImportError:
    pyautogui = None

# Gerekli kütüphane kontrolleri
try:
    import psutil
except ImportError:
    print("Hata: 'psutil' kütüphanesi yüklü değil. Lütfen 'pip install psutil' komutunu çalıştırın.")
    sys.exit(1)

try:
    from google import genai
    from google.genai import types
except ImportError:
    print("Hata: Yeni 'google-genai' kütüphanesi yüklü değil. Lütfen 'pip install google-genai' komutunu çalıştırın.")
    sys.exit(1)

app = Flask(__name__)

# =====================================================================
# GLOBAL TERMINAL LOG DEPOSU (Thread-Safe)
# =====================================================================
log_lock = threading.Lock()
terminal_logs = [
    {
        "time": datetime.datetime.now().strftime("%H:%M:%S"),
        "msg": "GemBot OS başlatıldı. Gemini 2.5 Flash bağlantısı için hazır.",
        "type": "success"
    }
]

def add_log(message: str, type="out"):
    """Terminal arayüzüne yeni bir log satırı ekler (out, cmd, success)"""
    with log_lock:
        timestamp = datetime.datetime.now().strftime("%H:%M:%S")
        if type == "cmd" and not message.startswith("$"):
            message = f"$ {message}"
        
        terminal_logs.append({
            "time": timestamp,
            "msg": message,
            "type": type
        })
        if len(terminal_logs) > 100:
            terminal_logs.pop(0)

# =====================================================================
# SYSTEM TOOLS (GEMINI'NIN KULLANACAĞI ARAÇLAR)
# =====================================================================

def terminal_komutu_calistir(komut: str) -> str:
    """Bilgisayarın terminalinde (cmd/bash/powershell) güvenli bir komut çalıştırır ve çıktısını döner."""
    add_log(komut, type="cmd")
    try:
        sonuc = subprocess.run(komut, shell=True, capture_output=True, text=True, timeout=15)
        stdout = sonuc.stdout.strip()
        stderr = sonuc.stderr.strip()
        
        response_lines = []
        if stdout:
            add_log(stdout, type="out")
            response_lines.append(stdout)
        if stderr:
            add_log(f"Hata/Uyarı: {stderr}", type="out")
            response_lines.append(f"Hata/Uyarı: {stderr}")
            
        if not stdout and not stderr:
            add_log("Komut çıktı üretmeden başarıyla tamamlandı.", type="success")
            return "Komut başarıyla çalıştırıldı (boş çıktı)."
            
        return "\n".join(response_lines)
    except Exception as e:
        hata_mesaji = f"Sistem hatası: {str(e)}"
        add_log(hata_mesaji, type="out")
        return hata_mesaji

def ekran_goruntusu_al() -> str:
    """O anki ekranın görüntüsünü alır ve 'ekran_goruntusu.png' adıyla kaydeder."""
    add_log("Ekran görüntüsü alma komutu tetiklendi.", type="cmd")
    if not pyautogui:
        msg = "Hata: 'pyautogui' veya gerekli ekran kütüphaneleri yüklü değil."
        add_log(msg, type="out")
        return msg
        
    try:
        dosya_adi = "ekran_goruntusu.png"
        pyautogui.screenshot(dosya_adi)
        add_log(f"Ekran görüntüsü başarıyla '{dosya_adi}' olarak kaydedildi.", type="success")
        return f"Ekran görüntüsü başarıyla '{dosya_adi}' olarak kaydedildi."
    except Exception as e:
        hata_mesaji = f"Ekran görüntüsü alınırken hata oluştu: {str(e)}"
        add_log(hata_mesaji, type="out")
        return hata_mesaji

def sistem_durumu_getir() -> str:
    """Bilgisayarın güncel CPU ve RAM kullanım durumunu raporlar."""
    cpu = psutil.cpu_percent(interval=0.1)
    ram = psutil.virtual_memory().percent
    durum = f"Sistem Durumu - CPU: %{cpu}, RAM: %{ram}"
    add_log(f"Sistem durumu sorgulandı: CPU %{cpu} | RAM %{ram}", type="success")
    return durum

fonksiyon_haritasi = {
    "terminal_komutu_calistir": terminal_komutu_calistir,
    "ekran_goruntusu_al": ekran_goruntusu_al,
    "sistem_durumu_getir": sistem_durumu_getir
}

# =====================================================================
# AGENT ÇALIŞMA DÖNGÜSÜ
# =====================================================================

def execute_agent_loop(client, user_message: str) -> str:
    sistem_talimati = (
        f"Sen kullanıcının bilgisayarını yöneten gelişmiş bir AI kontrol panelisin. Adın GemBot.\n"
        f"Kullanıcının işletim sistemi: {platform.system()}.\n"
        "Sana sağlanan fonksiyonları (tools) kullanarak kullanıcının isteklerini yerine getir.\n"
        "Eğer bir dosya oluşturmak, klasör listelemek, dosya taşımak veya sistem bilgisini sorgulamak gerekiyorsa, "
        "ilgili fonksiyonları çağır. Terminal komutlarını yazarken kullanıcının işletim sistemine uygun komutlar kullandığına emin ol.\n"
        "Yaptığın eylemleri teker teker açıkla. Terminalde komut çalıştığında çıktısını analiz edip kullanıcıya nihai cevabı ver."
    )
    
    contents = [user_message]
    max_iterations = 5
    
    for i in range(max_iterations):
        response = client.models.generate_content(
            model='gemini-2.5-flash',
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=sistem_talimati,
                tools=[terminal_komutu_calistir, ekran_goruntusu_al, sistem_durumu_getir],
                temperature=0.3
            )
        )
        
        if not response.function_calls:
            return response.text
            
        contents.append(response.candidates[0].content)
        
        parts = []
        for call in response.function_calls:
            if call.name in fonksiyon_haritasi:
                try:
                    tool_sonucu = fonksiyon_haritasi[call.name](**call.args)
                except Exception as e:
                    tool_sonucu = f"Hata oluştu: {str(e)}"
            else:
                tool_sonucu = f"Hata: '{call.name}' isimli fonksiyon sistemde tanımlı değil."
            
            parts.append(types.Part.from_function_response(
                name=call.name,
                response={"result": tool_sonucu}
            ))
        
        contents.append(types.Content(role="user", parts=parts))
        
    return "Maksimum işlem limitine ulaşıldı, ancak işlem tamamlanamadı."

# =====================================================================
# FLASK ENDPOINTS (API KATMANI)
# =====================================================================

@app.route('/')
def index():
    return render_template_string(HTML_TEMPLATE)

@app.route('/api/system_status')
def api_system_status():
    try:
        cpu = psutil.cpu_percent()
        ram_info = psutil.virtual_memory()
        
        temp = "N/A"
        if hasattr(psutil, "sensors_temperatures"):
            temps = psutil.sensors_temperatures()
            if temps and "coretemp" in temps:
                temp = f"{temps['coretemp'][0].current}°C"
            elif temps:
                first_sensor = list(temps.values())[0]
                if first_sensor:
                    temp = f"{first_sensor[0].current}°C"
                    
        return jsonify({
            "cpu": f"{cpu}%",
            "ram_used": f"{round(ram_info.used / (1024**3), 1)} GB",
            "ram_total": f"{round(ram_info.total / (1024**3), 1)} GB",
            "ram_percent": f"{ram_info.percent}%",
            "temp": temp,
            "os": platform.system()
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/terminal_logs')
def api_terminal_logs():
    with log_lock:
        return jsonify(terminal_logs)

@app.route('/api/clear_logs', methods=['POST'])
def api_clear_logs():
    global terminal_logs
    with log_lock:
        terminal_logs = [
            {
                "time": datetime.datetime.now().strftime("%H:%M:%S"),
                "msg": "Terminal kullanıcı tarafından sıfırlandı. GemBot dinlemede...",
                "type": "success"
            }
        ]
    return jsonify({"status": "success"})

@app.route('/api/chat', methods=['POST'])
def api_chat():
    data = request.json or {}
    user_message = data.get("message", "").strip()
    api_key = request.headers.get("X-Gemini-Key", "").strip() or os.environ.get("GEMINI_API_KEY", "")
    
    if not user_message:
        return jsonify({"error": "Mesaj boş olamaz!"}), 400
        
    if not api_key:
        return jsonify({
            "error": "API anahtarı bulunamadı! Lütfen sağ üstteki anahtar simgesine tıklayarak geçerli bir Gemini API Key girin."
        }), 400
        
    max_retries = 3
    retry_delay = 2  # saniye cinsinden bekleme süresi

    for attempt in range(max_retries):
        try:
            client = genai.Client(api_key=api_key)
            if attempt == 0:
                add_log(f"Kullanıcı komutu alındı: '{user_message}'", type="out")
            
            response_text = execute_agent_loop(client, user_message)
            return jsonify({"response": response_text})
            
        except Exception as e:
            error_str = str(e)
            # Eğer 503 meşguliyet hatasıysa ve hala deneme hakkımız varsa otomatik yeniden dene
            if "503" in error_str and attempt < max_retries - 1:
                add_log(f"Gemini sunucusu meşgul, otomatik yeniden deneniyor (Deneme {attempt + 1}/{max_retries})...", type="out")
                time.sleep(retry_delay)
                continue
            
            # Diğer tüm kalıcı hatalarda veya deneme hakkı bittiğinde hatayı fırlat
            add_log(f"İşlem sırasında hata: {error_str}", type="out")
            return jsonify({"error": f"Gemini API Hatası: {error_str}"}), 500

# =====================================================================
# FRONTEND ARAYÜZ TASARIMI (HTML/CSS/JS)
# =====================================================================
HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="tr">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>GemBot Dashboard</title>
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
    <link href="https://fonts.googleapis.com/css2?family=Fira+Code:wght@400;500&family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.1/css/all.min.css">
    <script src="https://cdn.jsdelivr.net/npm/marked/marked.min.js"></script>
    <style>
        * { box-sizing: border-box; margin: 0; padding: 0; }
        body { background-color: #1e1e1e; color: #cccccc; font-family: 'Inter', sans-serif; display: flex; justify-content: center; align-items: center; min-height: 100vh; overflow: hidden; }
        .slide-container { width: 100vw; height: 100vh; background-color: #1e1e1e; position: relative; overflow: hidden; display: flex; flex-direction: column; }
        .header { height: 45px; background-color: #252526; display: flex; justify-content: space-between; align-items: center; padding: 0 20px; font-size: 14px; border-bottom: 1px solid #3c3c3c; }
        .header-title { color: #fff; font-weight: 600; display: flex; align-items: center; }
        .header-actions { display: flex; align-items: center; gap: 15px; }
        .api-btn { background-color: #0e639c; color: #fff; border: none; padding: 6px 12px; font-size: 12px; font-weight: 600; border-radius: 4px; cursor: pointer; transition: background 0.2s; display: flex; align-items: center; gap: 6px; }
        .api-btn:hover { background-color: #1177bb; }
        .app-layout { display: flex; flex: 1; overflow: hidden; }
        .center-column { flex: 1; display: flex; flex-direction: column; border-right: 1px solid #3c3c3c; background-color: #1e1e1e; }
        .terminal-area { flex: 1; background-color: #181818; padding: 20px; font-family: 'Fira Code', monospace; font-size: 13px; color: #d4d4d4; overflow-y: auto; display: flex; flex-direction: column; }
        .terminal-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 15px; color: #858585; font-family: 'Inter', sans-serif; font-size: 11px; text-transform: uppercase; letter-spacing: 0.08em; border-bottom: 1px solid #2d2d2d; padding-bottom: 8px; }
        .clear-terminal-btn { background: none; border: none; color: #858585; cursor: pointer; display: flex; align-items: center; gap: 5px; font-family: 'Inter', sans-serif; font-size: 11px; text-transform: uppercase; transition: color 0.2s; }
        .clear-terminal-btn:hover { color: #ff5555; }
        .terminal-content { flex: 1; display: flex; flex-direction: column; gap: 6px; }
        .log-line { display: flex; gap: 12px; line-break: anywhere; white-space: pre-wrap; }
        .log-time { color: #569cd6; min-width: 70px; user-select: none; }
        .log-cmd { color: #ce9178; font-weight: 500; }
        .log-out { color: #d4d4d4; }
        .log-success { color: #4ec9b0; font-weight: 500; }
        .status-area { height: 50px; background-color: #252526; display: flex; align-items: center; padding: 0 20px; gap: 30px; font-size: 12px; border-top: 1px solid #3c3c3c; }
        .status-item { display: flex; align-items: center; gap: 8px; }
        .status-icon { font-size: 14px; }
        .status-value { font-family: 'Fira Code', monospace; font-weight: 600; color: #fff; }
        .ai-sidebar { width: 420px; background-color: #252526; display: flex; flex-direction: column; box-shadow: -5px 0 15px rgba(0,0,0,0.15); }
        .ai-header { padding: 15px 20px; border-bottom: 1px solid #3c3c3c; display: flex; align-items: center; justify-content: space-between; }
        .ai-header-left { display: flex; align-items: center; gap: 10px; }
        .ai-header-icon { color: #569cd6; font-size: 18px; }
        .ai-header-title { color: #fff; font-weight: 600; font-size: 14px; }
        .chat-history { flex: 1; padding: 20px; display: flex; flex-direction: column; gap: 15px; overflow-y: auto; }
        .message { display: flex; flex-direction: column; gap: 5px; max-width: 100%; }
        .msg-author { font-size: 11px; font-weight: 600; color: #858585; text-transform: uppercase; letter-spacing: 0.05em; }
        .msg-content { background-color: #2d2d2d; padding: 12px 14px; border-radius: 6px; font-size: 13px; line-height: 1.5; color: #d4d4d4; word-wrap: break-word; }
        .msg-content p { margin-bottom: 8px; }
        .msg-content p:last-child { margin-bottom: 0; }
        .msg-content code { font-family: 'Fira Code', monospace; background-color: #1e1e1e; padding: 2px 4px; border-radius: 3px; color: #e5c07b; }
        .msg-content ul, .msg-content ol { margin-left: 20px; margin-bottom: 8px; }
        .message.user { align-items: flex-end; }
        .message.user .msg-content { background-color: #0e639c; color: #fff; }
        .message.ai { align-items: flex-start; }
        .message.ai .msg-content { border: 1px solid #3c3c3c; background-color: #1e1e1e; }
        .typing-indicator { display: flex; gap: 5px; padding: 8px 12px; background-color: #1e1e1e; border: 1px solid #3c3c3c; border-radius: 6px; width: fit-content; }
        .typing-dot { width: 6px; height: 6px; background-color: #858585; border-radius: 50%; animation: bounce 1.4s infinite ease-in-out both; }
        .typing-dot:nth-child(1) { animation-delay: -0.32s; }
        .typing-dot:nth-child(2) { animation-delay: -0.16s; }
        @keyframes bounce { 0%, 80%, 100% { transform: scale(0); } 40% { transform: scale(1); } }
        .input-area { padding: 20px; border-top: 1px solid #3c3c3c; background-color: #1e1e1e; }
        .input-box { background-color: #2d2d2d; border: 1px solid #3c3c3c; border-radius: 6px; padding: 8px 12px; display: flex; align-items: center; gap: 10px; }
        .input-box input { background: none; border: none; color: #fff; font-size: 13px; flex: 1; outline: none; font-family: 'Inter', sans-serif; }
        .input-box input::placeholder { color: #858585; }
        .input-icon-btn { background: none; border: none; color: #858585; cursor: pointer; font-size: 14px; transition: color 0.2s; padding: 4px; }
        .input-icon-btn:hover { color: #fff; }
        .modal-overlay { position: fixed; top: 0; left: 0; right: 0; bottom: 0; background-color: rgba(0, 0, 0, 0.7); display: flex; justify-content: center; align-items: center; z-index: 1000; opacity: 0; pointer-events: none; transition: opacity 0.3s ease; }
        .modal-overlay.active { opacity: 1; pointer-events: auto; }
        .modal { background-color: #252526; border: 1px solid #3c3c3c; border-radius: 8px; width: 450px; padding: 25px; box-shadow: 0 10px 25px rgba(0,0,0,0.5); }
        .modal-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 20px; }
        .modal-title { color: #fff; font-size: 16px; font-weight: 600; }
        .close-btn { background: none; border: none; color: #858585; font-size: 18px; cursor: pointer; }
        .close-btn:hover { color: #fff; }
        .modal-body label { display: block; font-size: 12px; color: #858585; margin-bottom: 8px; text-transform: uppercase; letter-spacing: 0.05em; }
        .modal-input { width: 100%; background-color: #1e1e1e; border: 1px solid #3c3c3c; padding: 10px 12px; color: #fff; border-radius: 4px; font-family: 'Fira Code', monospace; font-size: 13px; outline: none; margin-bottom: 20px; }
        .modal-input:focus { border-color: #0e639c; }
        .save-btn { background-color: #0e639c; color: white; border: none; padding: 10px 15px; border-radius: 4px; font-size: 13px; font-weight: 600; cursor: pointer; width: 100%; }
        .save-btn:hover { background-color: #1177bb; }
        .key-warning { color: #ce9178; font-size: 12px; margin-top: 10px; display: flex; align-items: center; gap: 6px; }
        ::-webkit-scrollbar { width: 6px; }
        ::-webkit-scrollbar-track { background: #1e1e1e; }
        ::-webkit-scrollbar-thumb { background: #424242; border-radius: 3px; }
        ::-webkit-scrollbar-thumb:hover { background: #4f4f4f; }
    </style>
</head>
<body>

<div class="slide-container">
    <div class="header">
        <div class="header-title">
            <i class="fa-solid fa-robot" style="margin-right: 10px; color: #569cd6;"></i> 
            GemBot Control Panel <span style="font-size: 11px; color: #858585; margin-left: 10px;">v1.0.0 (Gemini 2.5 Flash Brain)</span>
        </div>
        <div class="header-actions">
            <button class="api-btn" onclick="toggleModal(true)">
                <i class="fa-solid fa-key"></i> Gemini API Key
            </button>
        </div>
    </div>

    <div class="app-layout">
        <div class="center-column">
            <div class="terminal-area">
                <div class="terminal-header">
                    <span><i class="fa-solid fa-terminal"></i> GemBot Core Terminal</span>
                    <div style="display: flex; align-items: center; gap: 15px;">
                        <button class="clear-terminal-btn" onclick="clearTerminalLogs()" title="Terminali Sıfırla (Cmd+K / Ctrl+L)">
                            <i class="fa-solid fa-trash-can"></i> Temizle
                        </button>
                        <span id="os-tag">Sistem Yükleniyor...</span>
                    </div>
                </div>
                <div class="terminal-content" id="terminal-content"></div>
            </div>

            <div class="status-area">
                <div class="status-item">
                    <i class="fa-solid fa-microchip status-icon" style="color: #c586c0;"></i>
                    <span style="color: #858585;">CPU:</span>
                    <span class="status-value" id="status-cpu">-%</span>
                </div>
                <div class="status-item">
                    <i class="fa-solid fa-memory status-icon" style="color: #4ec9b0;"></i>
                    <span style="color: #858585;">RAM:</span>
                    <span class="status-value" id="status-ram">0 / 0 GB (-%)</span>
                </div>
                <div class="status-item">
                    <i class="fa-solid fa-thermometer-half status-icon" style="color: #ce9178;"></i>
                    <span style="color: #858585;">TEMP:</span>
                    <span class="status-value" id="status-temp">N/A</span>
                </div>
                <div class="status-item" style="margin-left: auto;">
                    <i class="fa-solid fa-circle-check status-icon" style="color: #4ec9b0;" id="agent-status-icon"></i>
                    <span class="status-value" style="color: #4ec9b0;" id="agent-status-text">BAGLANTI HAZIR</span>
                </div>
            </div>
        </div>

        <div class="ai-sidebar">
            <div class="ai-header">
                <div class="ai-header-left">
                    <i class="fa-brands fa-google ai-header-icon"></i>
                    <span class="ai-header-title">GemBot Assistant</span>
                </div>
                <i class="fa-solid fa-brain" style="color: #858585;"></i>
            </div>

            <div class="chat-history" id="chat-history">
                <div class="message ai">
                    <span class="msg-author">GemBot</span>
                    <div class="msg-content">
                        GemBot aktif! Sistem yönetim üssüne hoş geldin. Bilgisayarından dosya listeleme, klasör açma veya terminal komutları çalıştırma gibi işlemleri doğrudan bana Türkçe söyleyerek yaptırabilirsin.
                    </div>
                </div>
            </div>

            <div class="input-area">
                <div class="input-box">
                    <input type="text" id="chat-input" placeholder="GemBot'a bir görev ver..." onkeydown="handleKeyDown(event)">
                    <button class="input-icon-btn" onclick="sendMessage()">
                        <i class="fa-regular fa-paper-plane"></i>
                    </button>
                </div>
                <div class="key-warning" id="no-key-warning" style="display: none;">
                    <i class="fa-solid fa-triangle-exclamation"></i> API Anahtarı girilmedi! Sağ üstten tanımlayın.
                </div>
            </div>
        </div>
    </div>
</div>

<div class="modal-overlay" id="api-modal">
    <div class="modal">
        <div class="modal-header">
            <div class="modal-title"><i class="fa-solid fa-key" style="color: #569cd6; margin-right: 8px;"></i> GemBot API Key Ayarı</div>
            <button class="close-btn" onclick="toggleModal(false)">&times;</button>
        </div>
        <div class="modal-body">
            <label for="api-key-input">Gemini API Key (v1.0+ / 2.5 Flash Uyumlu)</label>
            <input type="password" id="api-key-input" class="modal-input" placeholder="AIzaSy...">
            <p style="font-size: 11px; color: #858585; line-height: 1.4; margin-bottom: 20px;">
                API anahtarınız tarayıcınızın yerel depolama alanında (localStorage) saklanır ve sadece arka planda Gemini API'sine istek gönderirken kullanılır.
            </p>
            <button class="save-btn" onclick="saveApiKey()">Anahtarı Kaydet</button>
        </div>
    </div>
</div>

<script>
    let lastLogCount = 0;

    window.onload = function() {
        const storedKey = localStorage.getItem("gemini_api_key");
        if (storedKey) {
            document.getElementById("api-key-input").value = storedKey;
            document.getElementById("no-key-warning").style.display = "none";
        } else {
            document.getElementById("no-key-warning").style.display = "flex";
            toggleModal(true);
        }

        document.addEventListener('keydown', function(e) {
            if ((e.metaKey && e.key.toLowerCase() === 'k') || (e.ctrlKey && e.key.toLowerCase() === 'l')) {
                e.preventDefault();
                clearTerminalLogs();
            }
        });

        fetchSystemStatus();
        fetchTerminalLogs();
        setInterval(fetchSystemStatus, 2000);
        setInterval(fetchTerminalLogs, 1000);
    };

    async function clearTerminalLogs() {
        try {
            const res = await fetch('/api/clear_logs', { method: 'POST' });
            if (res.ok) {
                const container = document.getElementById("terminal-content");
                container.innerHTML = "";
                lastLogCount = 0;
                fetchTerminalLogs();
            }
        } catch (err) {
            console.error("Terminal sıfırlanırken hata oluştu:", err);
        }
    }

    function toggleModal(show) {
        const modal = document.getElementById("api-modal");
        if (show) modal.classList.add("active");
        else modal.classList.remove("active");
    }

    function saveApiKey() {
        const key = document.getElementById("api-key-input").value.trim();
        if (key) {
            localStorage.setItem("gemini_api_key", key);
            document.getElementById("no-key-warning").style.display = "none";
            toggleModal(false);
            appendLogSystem("API Anahtarı başarıyla güncellendi.");
        } else {
            localStorage.removeItem("gemini_api_key");
            document.getElementById("no-key-warning").style.display = "flex";
            alert("Lütfen geçerli bir anahtar girin.");
        }
    }

    function appendLogSystem(msg) {
        const time = new Date().toLocaleTimeString();
        const content = document.getElementById("terminal-content");
        const div = document.createElement("div");
        div.className = "log-line";
        div.innerHTML = `<span class="log-time">[${time}]</span><span class="log-success">${msg}</span>`;
        content.appendChild(div);
    }

    async function fetchSystemStatus() {
        try {
            const res = await fetch('/api/system_status');
            if (res.ok) {
                const data = await res.json();
                document.getElementById("status-cpu").innerText = data.cpu;
                document.getElementById("status-ram").innerText = `${data.ram_used} / ${data.ram_total} (${data.ram_percent})`;
                document.getElementById("status-temp").innerText = data.temp;
                document.getElementById("os-tag").innerText = `${data.os} - ACTIVE PROCESS`;
            }
        } catch (err) {
            console.error("Sistem durumu alınamadı:", err);
        }
    }

    async function fetchTerminalLogs() {
        try {
            const res = await fetch('/api/terminal_logs');
            if (res.ok) {
                const logs = await res.json();
                const container = document.getElementById("terminal-content");
                
                if (lastLogCount !== logs.length) {
                    container.innerHTML = "";
                    logs.forEach(log => {
                        const line = document.createElement("div");
                        line.className = "log-line";
                        
                        let typeClass = "log-out";
                        if (log.type === "cmd") typeClass = "log-cmd";
                        if (log.type === "success") typeClass = "log-success";

                        line.innerHTML = `
                            <span class="log-time">[${log.time}]</span>
                            <span class="${typeClass}">${log.msg}</span>
                        `;
                        container.appendChild(line);
                    });
                    
                    lastLogCount = logs.length;
                    const terminalArea = document.querySelector(".terminal-area");
                    terminalArea.scrollTop = terminalArea.scrollHeight;
                }
            }
        } catch (err) {
            console.error("Loglar çekilemedi:", err);
        }
    }

    function handleKeyDown(event) {
        if (event.key === "Enter") sendMessage();
    }

    async function sendMessage() {
        const input = document.getElementById("chat-input");
        const text = input.value.trim();
        const apiKey = localStorage.getItem("gemini_api_key") || "";

        if (!text) return;

        if (!apiKey) {
            alert("Lütfen önce sağ üst köşeden Gemini API anahtarınızı tanımlayın.");
            toggleModal(true);
            return;
        }

        appendChatMessage("You", text, true);
        input.value = "";

        setAgentStatus(true);
        const typingIndicator = showTypingIndicator();

        try {
            const res = await fetch('/api/chat', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-Gemini-Key': apiKey
                },
                body: JSON.stringify({ message: text })
            });

            removeTypingIndicator(typingIndicator);

            const data = await res.json();
            if (res.ok) {
                appendChatMessage("GemBot", data.response, false);
            } else {
                appendChatMessage("Sistem Hatası", data.error || "Bilinmeyen hata.", false);
            }
        } catch (err) {
            removeTypingIndicator(typingIndicator);
            appendChatMessage("Sistem Hatası", "Sunucu ile bağlantı kurulamadı.", false);
        } finally {
            setAgentStatus(false);
        }
    }

    function appendChatMessage(author, text, isUser) {
        const chatHistory = document.getElementById("chat-history");
        const msgDiv = document.createElement("div");
        msgDiv.className = `message ${isUser ? 'user' : 'ai'}`;
        
        const formattedText = isUser ? text : marked.parse(text);

        msgDiv.innerHTML = `
            <span class="msg-author">${author}</span>
            <div class="msg-content">${formattedText}</div>
        `;
        
        chatHistory.appendChild(msgDiv);
        chatHistory.scrollTop = chatHistory.scrollHeight;
    }

    function showTypingIndicator() {
        const chatHistory = document.getElementById("chat-history");
        const indicator = document.createElement("div");
        indicator.className = "message ai";
        indicator.id = "temp-typing";
        indicator.innerHTML = `
            <span class="msg-author">GemBot</span>
            <div class="typing-indicator">
                <div class="typing-dot"></div>
                <div class="typing-dot"></div>
                <div class="typing-dot"></div>
            </div>
        `;
        chatHistory.appendChild(indicator);
        chatHistory.scrollTop = chatHistory.scrollHeight;
        return indicator;
    }

    function removeTypingIndicator(element) {
        if (element) element.remove();
    }

    function setAgentStatus(working) {
        const icon = document.getElementById("agent-status-icon");
        const text = document.getElementById("agent-status-text");

        if (working) {
            icon.className = "fa-solid fa-spinner fa-spin status-icon";
            icon.style.color = "#569cd6";
            text.innerText = "GEMBOT ISLEMDE...";
            text.style.color = "#569cd6";
        } else {
            icon.className = "fa-solid fa-circle-check status-icon";
            icon.style.color = "#4ec9b0";
            text.innerText = "GEMBOT IDLE";
            text.style.color = "#4ec9b0";
        }
    }
</script>

</body>
</html>
"""

if __name__ == '__main__':
    print("=" * 60)
    print("GemBot Paneli Sunucusu Başlatılıyor...")
    print("Lütfen tarayıcınızdan şu adrese gidin: http://localhost:5001")
    print("=" * 60)
    app.run(debug=True, port=5001)