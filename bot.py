import os
import sys
import time
import subprocess
from pathlib import Path

# =====================================================================
# PYTHON 3.12+ VA 3.13+ UCHUN DINAMIK PATCH (XATOLIKLARNING OLDINI OLISH)
# =====================================================================
import collections
import collections.abc
if not hasattr(collections, 'Iterable'):
    collections.Iterable = collections.abc.Iterable

import typing
if not hasattr(typing, 'Match'):
    typing.Match = typing.Pattern  # O'zgarib ketgan tiplarni moslashtirish

# =====================================================================
# KUTUBXONALARNI IMPORT QILISH
# =====================================================================
try:
    from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
    from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, filters, ContextTypes
    import speech_recognition as sr
    from TTS.api import TTS
except ImportError as e:
    print(f"Kutubxonalarni yuklashda xato yuz berdi: {e}")
    print("Iltimos, 'pip install -r requirements.txt' buyrug'ini bajarganingizga ishonch hosil qiling.")
    sys.exit(1)

# =====================================================================
# SOZLAMALAR VA DOIMIYLAR (SIZ TAQDIM ETGAN MA'LUMOTLAR)
# =====================================================================
TOKEN = "8734482130:AAGg_kg2l2qct3wvgMYm-YaR86vCFcSdt4M"
ADMIN_ID = 8426582765

HOME = str(Path.home())
OUTPUT_DIR = os.path.join(HOME, "cloned_voices")
TEMP_DIR = os.path.join(HOME, ".temp_audio")

# Papkalarni avtomatik yaratish
for folder in [OUTPUT_DIR, TEMP_DIR]:
    os.makedirs(folder, exist_ok=True)

# =====================================================================
# AUDIO PROTSESSOR (FFMPEG VA STT)
# =====================================================================
class AudioProcessor:
    @staticmethod
    def convert_ogg_to_wav(ogg_path, wav_path):
        """Telegram (.ogg) faylini model tushunadigan Mono, 16kHz (.wav) ga o'tkazadi"""
        try:
            command = [
                'ffmpeg', '-i', ogg_path, 
                '-acodec', 'pcm_s16le', 
                '-ac', '1', 
                '-ar', '16000', 
                wav_path, '-y'
            ]
            subprocess.run(command, capture_output=True, check=True)
            return True
        except Exception as e:
            print(f"FFmpeg konvertatsiya xatosi: {e}")
            return False

    @staticmethod
    def recognize_speech(wav_path):
        """Ovozli xabardan o'zbekcha nutqni matnga aylantirish (Speech-to-Text)"""
        recognizer = sr.Recognizer()
        with sr.AudioFile(wav_path) as source:
            audio_data = recognizer.record(source)
            try:
                text = recognizer.recognize_google(audio_data, language="uz-UZ")
                return text
            except sr.UnknownValueError:
                return None
            except sr.RequestError:
                return "API_ERROR"

# =====================================================================
# OVOZ NUSXALASH SINFI (XTTS V2)
# =====================================================================
class VoiceCloner:
    def __init__(self):
        self.tts = None
        self.user_sessions = {}
    
    def load_tts(self):
        """Modelni xotiraga xavfsiz yuklash"""
        if self.tts is None:
            try:
                print("XTTS v2 modeli yuklanmoqda (Birinchi marta yuklanayotganda bir necha daqiqa olishi mumkin)...")
                # Render va CPU serverlar uchun gpu=False majburiy
                self.tts = TTS("tts_models/multilingual/multi-dataset/xtts_v2", gpu=False)
                print("Model muvaffaqiyatli yuklandi!")
            except Exception as e:
                print(f"Model yuklashda jiddiy xato: {e}")
                return False
        return True
    
    def clone(self, voice_path, text):
        if not self.load_tts():
            return None, "TTS modelini xotiraga yuklab bo'lmadi."
        
        out_path = os.path.join(OUTPUT_DIR, f"clone_{int(time.time())}.wav")
        try:
            # O'zbek tili rasmiy ravishda 'uz' kodi bilan uzatiladi
            self.tts.tts_to_file(text=text, speaker_wav=voice_path, language="uz", file_path=out_path)
            return out_path, "success"
        except Exception as e:
            return None, str(e)

cloner = VoiceCloner()

# =====================================================================
# TELEGRAM BOT HANDLERLARI
# =====================================================================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if user_id != ADMIN_ID:
        await update.message.reply_text("Ruxsat berilmagan! ❌")
        return
    
    keyboard = [[InlineKeyboardButton("Ovoz nusxalashni boshlash 🎙", callback_data="clone")]]
    await update.message.reply_text(
        "🤖 **Ovoz nusxalovchi botga xush kelibsiz!**\n\n"
        "1. Avval kimningdir **3-5 soniyalik** toza ovozli xabarini yuboring.\n"
        "2. Keyin botga o'sha ovozda aytilishi kerak bo'lgan **matn yozing** yoki **boshqa ovozli xabar yuboring**.",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="Markdown"
    )

async def handle_voice(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if user_id != ADMIN_ID:
        return

    # Agar foydalanuvchida etalon (andoza) ovoz bo'lmasa - birinchi ovoz deb saqlaymiz
    if user_id not in cloner.user_sessions:
        voice = update.message.voice
        file = await context.bot.get_file(voice.file_id)
        
        ogg_path = os.path.join(TEMP_DIR, f"src_{user_id}_{int(time.time())}.ogg")
        await file.download_to_drive(ogg_path)
        
        wav_path = ogg_path.replace('.ogg', '.wav')
        if not AudioProcessor.convert_ogg_to_wav(ogg_path, wav_path):
            await update.message.reply_text("❌ Ovoz faylini qayta ishlashda FFmpeg xatosi yuz berdi. Tizimda FFmpeg o'rnatilganini tekshiring.")
            if os.path.exists(ogg_path): os.remove(ogg_path)
            return
            
        cloner.user_sessions[user_id] = wav_path
        if os.path.exists(ogg_path): os.remove(ogg_path)
        
        await update.message.reply_text("📥 **Ovoz namunasi qabul qilindi!**\n\nEndi menga matn yuboring yoki o'qib berishim uchun boshqa ovozli xabar yuboring.")
    
    # Agar andoza ovoz allaqachon bo'lsa - ikkinchi ovozni matnga aylantirib, birinchisining ovozida o'qiymiz
    else:
        await update.message.reply_text("🎙 Ikkinchi ovoz qabul qilindi. Uni o'zbekcha matnga aylantiryapman...")
        
        voice = update.message.voice
        file = await context.bot.get_file(voice.file_id)
        
        ogg_path = os.path.join(TEMP_DIR, f"tgt_{user_id}_{int(time.time())}.ogg")
        await file.download_to_drive(ogg_path)
        
        wav_path = ogg_path.replace('.ogg', '.wav')
        AudioProcessor.convert_ogg_to_wav(ogg_path, wav_path)
        
        # Speech-to-Text (Ovozdan matnga)
        recognized_text = AudioProcessor.recognize_speech(wav_path)
        
        if os.path.exists(ogg_path): os.remove(ogg_path)
        if os.path.exists(wav_path): os.remove(wav_path)
        
        if not recognized_text:
            await update.message.reply_text("❌ Ovozdan so'zlarni ajratib bo'lmadi. Iltimos aniqroq gapiring.")
            return
        elif recognized_text == "API_ERROR":
            await update.message.reply_text("❌ Google STT tarmog'ida xatolik. Keyinroq urunib ko'ring yoki to'g'ridan-to'g'ri matn yozing.")
            return
            
        await update.message.reply_text(f"🗣 **Aniqlangan matn:**\n_\"{recognized_text}\"_\n\n⏳ Ovoz klonlanmoqda, kuting...")
        await process_cloning_action(update, user_id, recognized_text)

async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if user_id != ADMIN_ID:
        return
        
    text = update.message.text
    if user_id not in cloner.user_sessions:
        await update.message.reply_text("⚠️ Avval ovoz namunasini (Voice) yuboring!")
        return
        
    await update.message.reply_text("⏳ Ovoz nusxalanmoqda, biroz kuting...")
    await process_cloning_action(update, user_id, text)

async def process_cloning_action(update: Update, user_id: int, text: str):
    """Klonlash va yuborish amaliyoti"""
    voice_path = cloner.user_sessions[user_id]
    
    # Klonlashni boshlash
    out_path, status = cloner.clone(voice_path, text)
    
    if out_path and os.path.exists(out_path):
        with open(out_path, 'rb') as f:
            await update.message.reply_voice(
                voice=f, 
                caption=f"✅ Muvaffaqiyatli bajarildi!\n\n📝 O'qilgan matn: {text[:80]}..."
            )
        try: os.remove(out_path)
        except: pass
    else:
        await update.message.reply_text(f"❌ Xatolik yuz berdi: {status}")
        
    # Seansni tozalash
    if os.path.exists(voice_path): 
        try: os.remove(voice_path)
        except: pass
    del cloner.user_sessions[user_id]

async def callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    await query.edit_message_text("🎙 Tayyor! Menga 3-5 soniyalik ovozli xabar (Voice) yuboring.")

# =====================================================================
# ASOSIY ISHGA TUSHIRISH (MAIN)
# =====================================================================
def main():
    # Modelni bot yoqilishidan oldin yuklab olish (Yuklanish jarayonini terminalda ko'rish uchun)
    cloner.load_tts()
    
    app = Application.builder().token(TOKEN).build()
    
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.VOICE, handle_voice))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    app.add_handler(CallbackQueryHandler(callback_handler))
    
    print("Bot muvaffaqiyatli ishga tushdi! Telegramdan /start bosing.")
    app.run_polling()

if __name__ == "__main__":
    main()
