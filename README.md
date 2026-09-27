# 🤖 GemBot — Multimodal Ekran, Ses ve Görev Otomasyon Botu

GemBot; Google'ın gelişmiş multimodal **Gemini AI** modellerini ve Python otomasyon kütüphanelerini kullanarak işletim sisteminizi izleyen, ekran görüntülerini analiz eden ve görevleri yürüten akıllı bir masaüstü asistanıdır.

---

## 🌟 Öne Çıkan Özellikler
- **Multimodal Ekran Analizi:** `pyautogui` ve `Pillow` kullanarak ekranın anlık görüntüsünü yakalar ve Gemini ile görsel analiz yapar.
- **Sistem Kaynak İzleme:** `psutil` entegrasyonu ile CPU, RAM ve aktif süreçlerin durumunu raporlar.
- **Web Kontrol Paneli:** Flask tabanlı hafif web arayüzü sayesinde tarayıcıdan kontrol edilebilir ve çıktılar anlık izlenebilir.
- **Görev Otomasyonu:** Arka planda bağımsız iş parçacıkları (threading) ile kesintisiz çalışma.

---

## 🛠️ Kurulum & Çalıştırma

1. **Sanal ortam oluşturun ve aktif edin:**
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```

2. **Gereksinimleri yükleyin:**
   ```bash
   pip install flask psutil pyautogui pillow google-genai
   ```

3. **Gemini API Anahtarınızı Tanımlayın:**
   ```bash
   export GEMINI_API_KEY="your_gemini_api_key_here"
   ```

4. **Uygulamayı başlatın:**
   ```bash
   python3 main.py
   ```
