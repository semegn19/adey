"""Localized Telegram templates, inline keyboards, and TG-9 message splitting."""

import re

from telegram import InlineKeyboardButton, InlineKeyboardMarkup

from app.modules.auth.schemas import SupportedLang
from app.modules.rag.safety import get_disclaimer

TELEGRAM_MAX_LEN = 4000

START_INTRO: dict[str, str] = {
    "en": (
        "Hello — I am Adey, the automated support assistant. I can make mistakes and do not "
        "replace legal, medical, or counseling professionals.\n\n"
        "🔒 Privacy Notice:\n"
        "• Telegram bot chats are NOT end-to-end encrypted and messages stay in your "
        "chat history.\n"
        "• Do NOT share your real name, phone number, or exact location here.\n"
        "• You can delete this chat anytime (tap chat header → Delete Chat) and hide lock-screen "
        "notification previews in Telegram Settings → Notifications.\n\n"
        "Choose your language or an option below:"
    ),
    "am": (
        "ሰላም — እኔ Adey ነኝ፣ አውቶማቲክ የድጋፍ ረዳት ነኝ። ስህተት ልሰራ እችላለሁ እና የሕግ፣ የሕክምና ወይም የምክር "
        "ባለሙያዎችን አልተካም።\n\n"
        "🔒 የግላዊነት ማሳሰቢያ፦\n"
        "• የTelegram ቦት ውይይቶች end-to-end የተመሰጠሩ አይደሉም፤ መልዕክቶች በውይይት ታሪክ ውስጥ ይቆያሉ።\n"
        "• እባክዎ ትክክለኛ ስምዎን፣ ስልክ ቁጥርዎን ወይም ትክክለኛ አድራሻዎን እዚህ አያጋሩ።\n"
        "• በማንኛውም ጊዜ ውይይቱን ማጥፋት (Delete Chat) እና በSettings → Notifications ላይ "
        "የማያ ገጽ መልዕክት መደበቅ ይችላሉ።\n\n"
        "ቋንቋዎን ወይም ከታች ያለውን አማራጭ ይምረጡ፦"
    ),
    "om": (
        "Akkam — Ani Adey ti, gargaaraa deeggarsa ofumaan hojjetu dha. Dogoggora uumuu nan "
        "danda'a, ogeeyyii seeraa, yaalaa ykn gorsaa hin bakka bu'u.\n\n"
        "🔒 Hubachiisa Iccitii:\n"
        "• Haasaan Telegram bootaa iccitii end-to-end hin qabu; ergaawwan seenaa haasaa "
        "keessatti hafu.\n"
        "• Maqaa kee dhugaa, lakkoofsa bilbilaa ykn teessoo sirrii asitti hin qoodin.\n"
        "• Yeroo barbaadde haasaa kana haquu (Delete Chat) fi beeksisa iskiriinii cufaa "
        "Settings → Notifications keessatti dhoksuu dandeessa.\n\n"
        "Afaan kee ykn filannoo armaan gadii filadhu:"
    ),
    "ti": (
        "ሰላም — ኣነ Adey እየ፣ ኣውቶማቲክ ናይ ደገፍ ሓጋዚ እየ። ጌጋ ክገብር ይኽእል እየ፤ ንክኢላታት ሕጊ፣ "
        "ሕክምና ወይ ምኽሪ ኣይትክእን።\n\n"
        "🔒 ናይ ምስጢር መተሓሳሰቢ፦\n"
        "• ናይ Telegram ቦት ዝርርባት end-to-end ዝተሓለዉ ኣይኮኑን፤ መልእኽትታት ኣብ ታሪኽ ዝርርብ ይጸንሑ።\n"
        "• ናይ ብሓቂ ስምኩም፣ ቁፅሪ ስልኪ ወይ ትኽክለኛ ኣድራሻ ኣይትላኣኹ።\n"
        "• ዝኾነ እዋን ነዚ ዝርርብ ክትድምስሱ (Delete Chat) ከምኡ'ውን ኣብ Settings → Notifications "
        "ምልክት መልእኽቲ ክትሓብኡ ትኽእሉ።\n\n"
        "ቋንቋኹም ወይ ካብ ታሕቲ ዘሎ ኣማራጺ ምረጹ፦"
    ),
    "so": (
        "Nabad — Waxaan ahay Adey, kaaliyaha otomaatiga ah ee taageerada. Waan qaldami karaa "
        "mana beddelo khubarada sharciga, caafimaadka, ama la-talinta.\n\n"
        "🔒 Ogeysiiska Qarsoodiga:\n"
        "• Wada-sheekaysiga bot-ka Telegram ma aha mid sir ah (not end-to-end encrypted); "
        "fariimuhu way ku haraan taariikhda.\n"
        "• Ha la wadaagin magacaaga dhabta ah, lambarka taleefanka, ama goobtaada saxda ah.\n"
        "• Waad tirtiri kartaa wada-sheekaysigan wakhti kasta (Delete Chat) waxaadna qarin "
        "kartaa ogeysiisyada shaashadda (Settings → Notifications).\n\n"
        "Dooro luqaddaada ama ikhtiyaar hoose:"
    ),
}

PRIVACY_TEXT: dict[str, str] = {
    "en": (
        "🔒 Privacy & Safety on Telegram:\n"
        "1. This server does NOT log or save your messages, name, or audio.\n"
        "2. However, Telegram stores chat history on your device and Telegram's servers.\n"
        "3. To stay safer: avoid sharing real names, phone numbers, or exact addresses.\n"
        "4. How to delete this chat: tap the bot name at the top → ⋮ → Delete Chat (for both).\n"
        "5. Hide previews: Telegram Settings → Notifications and Sounds → turn off Message Preview."
    ),
    "am": (
        "🔒 በTelegram ላይ ግላዊነት እና ደህንነት፦\n"
        "1. ይህ ሰርቨር መልዕክቶችዎን፣ ስምዎን ወይም ድምፅዎን አይመዘግብም።\n"
        "2. ነገር ግን Telegram ውይይቱን በስልክዎ እና በTelegram ሰርቨር ላይ ያስቀምጣል።\n"
        "3. ለደህንነትዎ ትክክለኛ ስም፣ ስልክ ቁጥር ወይም አድራሻ አይላኩ።\n"
        "4. ውይይቱን ለማጥፋት፦ ከላይ ያለውን የቦት ስም ይንኩ → ⋮ → Delete Chat።\n"
        "5. ማሳወቂያ ለመደበቅ፦ Settings → Notifications → Message Preview ያጥፉ።"
    ),
    "om": (
        "🔒 Iccitii fi Nageenya Telegram Irratti:\n"
        "1. Sarvarri kun ergaa kee, maqaa kee ykn sagalee kee hin galmeessu, hin kuusuus.\n"
        "2. Haa ta'u malee, Telegram seenaa haasaa bilbila kee fi sarvara Telegram irratti kuusa.\n"
        "3. Nageenya keetiif maqaa dhugaa, lakkoofsa bilbilaa ykn teessoo sirrii hin ergin.\n"
        "4. Haasaa kana haquuf: gubbaa irraa maqaa bootaa tuqi → ⋮ → Delete Chat (for both).\n"
        "5. Beeksisa dhoksuuf: Telegram Settings → Notifications → Message Preview cufi."
    ),
    "ti": (
        "🔒 ምስጢራውነትን ድሕነትን ኣብ Telegram፦\n"
        "1. እዚ ሰርቨር መልእኽትታትኩም፣ ስምኩም ወይ ድምፅኹም ኣይምዝግብን ኣይዕቅብን።\n"
        "2. እንተኾነ ግን Telegram ነቲ ዝርርብ ኣብ ስልክኹምን ሰርቨራት Telegramን የቐምጦ እዩ።\n"
        "3. ንደሕንነትኩም ናይ ብሓቂ ስም፣ ቁፅሪ ስልኪ ወይ ትኽክለኛ ኣድራሻ ኣይትላኣኹ።\n"
        "4. ነዚ ዝርርብ ንምድምሳስ፦ ኣብ ላዕሊ ዘሎ ስም ቦት ጠውቑ → ⋮ → Delete Chat (for both)።\n"
        "5. ምልክት መልእኽቲ ንምሕባእ፦ Settings → Notifications → Message Preview ኣጥፍኡ።"
    ),
    "so": (
        "🔒 Qarsoodiga & Badbaadada Telegram:\n"
        "1. Server-kan ma diiwaangeliyo mana kaydiyo fariimahaaga, magacaaga, ama codkaaga.\n"
        "2. Si kastaba ha ahaatee, Telegram wuxuu taariikhda ku kaydiyaa qalabkaaga iyo "
        "server-kiisa.\n"
        "3. Badbaadadaada awgeed: ha la wadaagin magac dhab ah, lambar taleefan, ama cinwaan.\n"
        "4. Sida loo tirtiro wada-sheekaysigan: taabo magaca bot-ka kore → ⋮ → Delete Chat.\n"
        "5. Qari ogeysiisyada: Telegram Settings → Notifications → dami Message Preview."
    ),
}

HELP_TEXT: dict[str, str] = {
    "en": (
        "❓ How to use Adey:\n"
        "• Send a text question or voice note in English, Amharic (including Latin-script "
        "Amharic), Afaan Oromoo, Tigrinya, or Somali.\n"
        "• /emergency — Immediate crisis hotlines (7711, 991, 907)\n"
        "• /services — Find verified One-Stop Centers, hospitals & legal aid by region\n"
        "• /language — Switch language\n"
        "• /privacy — Privacy & how to delete chat history\n"
        "• /clear — Reset your session language"
    ),
    "am": (
        "❓ Adeyን እንዴት መጠቀም ይቻላል፦\n"
        "• ጥያቄዎን በጽሑፍ ወይም በድምፅ መልዕክት (በእንግሊዝኛ፣ አማርኛ፣ ኦሮምኛ፣ ትግርኛ ወይም ሶማልኛ) ይላኩ።\n"
        "• /emergency — አስቸኳይ የእርዳታ ስልክ መስመሮች (7711, 991, 907)\n"
        "• /services — የተረጋገጡ ማዕከላትን በክልል ለመፈለግ\n"
        "• /language — ቋንቋ ለመቀየር\n"
        "• /privacy — የግላዊነት እና ውይይት የማጥፋት መመሪያ\n"
        "• /clear — የቋንቋ ምርጫን ዳግም ለማስጀመር"
    ),
    "om": (
        "❓ Adey akkamitti fayyadamtu:\n"
        "• Gaaffii keessan barreeffamaan ykn sagaleedhaan Afaan Oromoo, Amaariffa, Ingiliffa, "
        "Tigriffa ykn Somaaleetiin ergaa.\n"
        "• /emergency — Bilbiloota gargaarsa hatattamaa (7711, 991, 907)\n"
        "• /services — Wiirtuuwwan mirkanaa'an, hospitaalaa fi gargaarsa seeraa "
        "naannoodhaan barbaadi\n"
        "• /language — Afaan jijjiiri\n"
        "• /privacy — Iccitii fi akkataa seenaa haasaa itti haqan\n"
        "• /clear — Filannoo afaanii haqii jalqabaatti deebisi"
    ),
    "ti": (
        "❓ ንAdey ከመይ ትጥቀሙሉ፦\n"
        "• ሕቶኹም ብጽሑፍ ወይ ብድምፂ (ብትግርኛ፣ ኣምሓርኛ፣ ኦሮምኛ፣ እንግሊዝኛ ወይ ሶማልኛ) ልኣኹ።\n"
        "• /emergency — ህፁፅ ናይ ሓገዝ ስልኪ መስመራት (7711, 991, 907)\n"
        "• /services — ዝተረጋገፁ ማእከላት ጥዕናን ሕጋዊ ደገፍን ብክልል ንምድላይ\n"
        "• /language — ቋንቋ ንምቕያር\n"
        "• /privacy — መምርሒ ምስጢራውነትን ምድምሳስ ዝርርብን\n"
        "• /clear — ምርጫ ቋንቋ ዳግም ንምጅማር"
    ),
    "so": (
        "❓ Sida loo isticmaalo Adey:\n"
        "• Soo dir su'aal qoraal ah ama cod ah oo ku baxda Af-Soomaali, Ingiriisi, Amxaari, "
        "Afaan Oromoo, ama Tigrinya.\n"
        "• /emergency — Khadadka gurmadka degdegga ah (7711, 991, 907)\n"
        "• /services — Ka raadi gobol ahaan xarumaha la xaqiijiyey, isbitaallada & "
        "caawimaadda sharciga\n"
        "• /language — Beddel luqadda\n"
        "• /privacy — Qarsoodiga & sida loo tirtiro taariikhda wada-sheekaysiga\n"
        "• /clear — Dib u deji luqadda fadhiga"
    ),
}

EMERGENCY_BLOCK: dict[str, str] = {
    "en": (
        "🚨 Emergency & Verified Ethiopian Hotlines:\n"
        "• 7711 — EWLA National Toll-Free SGBV Legal Aid & Counseling Hotline\n"
        "• 991 — Ethiopian Emergency / Police\n"
        "• 907 — Ethiopian Red Cross Emergency Ambulance (24/7)\n"
        "• 0905012823 — UNHCR Addis Ababa GBV Call Centre\n\n"
        "If you are in immediate danger, move to a safer place if you can and reach out to "
        "trusted people. You decide what to do next."
    ),
    "am": (
        "🚨 አስቸኳይ እና የተረጋገጡ የኢትዮጵያ የእርዳታ ስልክ መስመሮች፦\n"
        "• 7711 — EWLA ነፃ የሕግ ድጋፍ እና የምክር ስልክ መስመር\n"
        "• 991 — የአደጋ ጊዜ / ፖሊስ\n"
        "• 907 — የኢትዮጵያ ቀይ መስቀል አምቡላንስ (24/7)\n"
        "• 0905012823 — UNHCR አዲስ አበባ የGBV የጥሪ ማዕከል\n\n"
        "አሁን በአካላዊ አደጋ ላይ ከሆኑ በተቻለ መጠን ወደ ደህና ቦታ ይሂዱ። ቀጥሎ ምን ማድረግ እንዳለብዎ "
        "እርስዎ ይወስናሉ።"
    ),
    "om": (
        "🚨 Bilbiloota Hatattamaa fi Mirkanaa'an Itoophiyaa:\n"
        "• 7711 — EWLA Bilbila Bilisaa Gargaarsa Seeraa fi Gorsaa (SGBV)\n"
        "• 991 — Balaa Tasaa / Poolisii Itoophiyaa\n"
        "• 907 — Ambulaansii Fannoo Diimaa Itoophiyaa (24/7)\n"
        "• 0905012823 — Wiirtuu Bilbilaa GBV UNHCR Finfinnee\n\n"
        "Yoo amma balaa qaamaa keessa jirtu ta'e, yoo danda'ame gara iddoo nageenya qabuutti "
        "siqii namoota amantu qunnami. Waan itti aansee gootu ofuma keetii murteessita."
    ),
    "ti": (
        "🚨 ህፁፅን ዝተረጋገፁን ናይ ኢትዮጵያ መስመራት ሓገዝ፦\n"
        "• 7711 — EWLA ነፃ ሃገራዊ መስመር ሕጋዊ ደገፍን ምኽርን\n"
        "• 991 — ህፁፅ ሓደጋ / ፖሊስ\n"
        "• 907 — ቀይሕ መስቀል ኢትዮጵያ ኣምቡላንስ (24/7)\n"
        "• 0905012823 — UNHCR ኣዲስ ኣበባ ማእከል ደገፍ GBV\n\n"
        "ሕዚ ኣብ ቀጥታዊ ሓደጋ እንተሃሊኹም፣ እንተተኻኢሉ ናብ ውሑስ ቦታ ተንቀሳቐሱ። ቀጺልኩም እንታይ "
        "ከም እትገብሩ ባዕልኹም ትውስኑ።"
    ),
    "so": (
        "🚨 Khadadka Degdegga ah & Kuwa La Xaqiijiyey ee Itoobiya:\n"
        "• 7711 — EWLA Khadka Bilaashka ah ee Kaalmada Sharciga & La-talinta\n"
        "• 991 — Gurmadka Degdegga ah / Booliska\n"
        "• 907 — Ambalaasta Laanqayrta Cas ee Itoobiya (24/7)\n"
        "• 0905012823 — Xarunta Wicitaanka GBV ee UNHCR Addis Ababa\n\n"
        "Haddii aad hadda halis degdeg ah ku jirto, u guur meel ammaan ah haddii ay suurtogal "
        "tahay oo la xiriir dad aad ku kalsoon tahay. Adigaa go'aamiya waxa xiga."
    ),
}

UNSUPPORTED_MEDIA_TEXT: dict[str, str] = {
    "en": (
        "Images, stickers, documents, videos, and location pins are not supported here yet. "
        "For your safety, please do not send personal photos or exact locations. "
        "You can send a text question, a voice note, or tap /emergency for immediate hotlines."
    ),
    "am": (
        "ፎቶዎች፣ ስቲከሮች፣ ፋይሎች፣ ቪዲዮዎች እና የአካባቢ መጋሪያዎች እዚህ ገና አይደገፉም። "
        "ለደህንነትዎ እባክዎ የግል ፎቶዎችን ወይም ትክክለኛ አድራሻ አይላኩ። "
        "ጥያቄዎን በጽሑፍ ወይም በድምፅ መልዕክት መላክ፣ ወይም /emergency መጠቀም ይችላሉ።"
    ),
    "om": (
        "Suuroonni, istikeroonni, dookumentoonni, viidiyoonnii fi bakka agarsiistonni asitti "
        "ammatti hin deeggaraman. Nageenya keetiif suuraa dhuunfaa ykn teessoo sirrii hin ergin. "
        "Gaaffii kee barreeffamaan ykn sagaleedhaan erguu, ykn /emergency tuquu dandeessa."
    ),
    "ti": (
        "ስእልታት፣ ስቲከራት፣ ሰነዳት፣ ቪድዮታትን ምልክት ቦታን ኣብዚ ገና ኣይድገፉን እዮም። "
        "ንደሕንነትኩም በጃኹም ናይ ብሕቲ ስእልታት ወይ ትኽክለኛ ኣድራሻ ኣይትላኣኹ። "
        "ሕቶኹም ብጽሑፍ ወይ ብድምፂ ክትልእኹ ወይ /emergency ክትጥቀሙ ትኽእሉ።"
    ),
    "so": (
        "Sawirrada, istikarrada, dukumeentiyada, muuqaallada, iyo goobaha halkan laguma "
        "taageero weli. Badbaadadaada awgeed, fadlan ha soo dirin sawirro gaar ah ama goobtaada "
        "saxda ah. Waxaad soo diri kartaa su'aal qoraal ama cod ah, ama taabo /emergency."
    ),
}

VOICE_RETRY_TEXT: dict[str, str] = {
    "en": (
        "I could not hear that voice note clearly. Please try again in a quiet place, send a "
        "text message, or use /emergency (7711 / 991 / 907)."
    ),
    "am": (
        "የድምፅ መልዕክቱን በግልጽ መስማት አልቻልኩም። እባክዎ ጸጥ ባለ ቦታ እንደገና ይሞክሩ፣ በጽሑፍ ይላኩ "
        "ወይም /emergency (7711 / 991 / 907) ይጠቀሙ።"
    ),
    "om": (
        "Ergaa sagalee sana sirriitti dhaga'uu hin dandeenye. Bakka tasgabbaa'aa ta'etti irra "
        "deebi'ii yaali, barreeffamaan ergi, ykn /emergency (7711 / 991 / 907) fayyadami."
    ),
    "ti": (
        "ነቲ ናይ ድምፂ መልእኽቲ ብንፁር ክሰምዖ ኣይከኣልኩን። በጃኹም ኣብ ህዱእ ቦታ እንደገና ፈትኑ፣ "
        "ብጽሑፍ ልኣኹ ወይ /emergency (7711 / 991 / 907) ተጠቐሙ።"
    ),
    "so": (
        "Si cad uma maqlin fariinta codka. Fadlan mar kale isku day meel deggan, soo dir "
        "qoraal, ama isticmaal /emergency (7711 / 991 / 907)."
    ),
}

SERVICE_BUSY_TEXT: dict[str, str] = {
    "en": (
        "The support service is temporarily busy. Please try again in a moment, or call "
        "7711 (EWLA), 991, or 907 (ambulance) for immediate assistance."
    ),
    "am": (
        "አገልግሎቱ ለጊዜው ተጨናንቋል። እባክዎ ከጥቂት ጊዜ በኋላ እንደገና ይሞክሩ፣ ወይም ለአስቸኳይ እርዳታ "
        "7711 (EWLA)፣ 991 ወይም 907 ይደውሉ።"
    ),
    "om": (
        "Tajaajilli kun yeroodhaaf hojii baay'ee qaba. Maaloo yeroo muraasa booda irra deebi'aa "
        "yaalaa, ykn gargaarsa hatattamaaf 7711 (EWLA), 991, ykn 907 bilbilaa."
    ),
    "ti": (
        "እቲ ኣገልግሎት ንግዚኡ ብዝሒ ስራሕ ኣለዎ። በጃኹም ድሕሪ ቁሩብ ደቓይቕ እንደገና ፈትኑ፣ ወይ "
        "ንህፁፅ ሓገዝ 7711 (EWLA)፣ 991 ወይ 907 ደውሉ።"
    ),
    "so": (
        "Adeegga taageerada ayaa hadda mashquul ah. Fadlan dib u isku day wax yar ka dib, ama "
        "wac 7711 (EWLA), 991, ama 907 (ambalaas) si aad u hesho caawimaad degdeg ah."
    ),
}

CLEAR_TEXT: dict[str, str] = {
    "en": "Session preference cleared. Use /start anytime, or delete this chat in Telegram.",
    "am": "የቋንቋ ምርጫ ጸድቷል። በማንኛውም ጊዜ /start ይጠቀሙ፣ ወይም ይህን ውይይት በTelegram ውስጥ ያጥፉ።",
    "om": (
        "Filannoon afaanii haqameera. Yeroo barbaadde /start fayyadami, ykn Telegram "
        "keessatti haasaa kana haqi."
    ),
    "ti": "ምርጫ ቋንቋ ተደምሲሱ ኣሎ። ዝኾነ እዋን /start ተጠቐሙ፣ ወይ ነዚ ዝርርብ ኣብ Telegram ደምስሱ።",
    "so": (
        "Doorashada luqadda waa la nadiifiyey. Isticmaal /start wakhti kasta, ama ka "
        "tirtir wada-sheekaysigan Telegram."
    ),
}

SERVICES_REGION_PROMPT: dict[str, str] = {
    "en": (
        "🏥 Select a region or city to look up verified support services (shelters are kept "
        "confidential; call before you go):"
    ),
    "am": (
        "🏥 የተረጋገጡ የድጋፍ አገልግሎቶችን ለመፈለግ ክልል ወይም ከተማ ይምረጡ (መጠለያዎች በምስጢር ይያዛሉ፤ "
        "ከመሄድዎ በፊት ይደውሉ)፦"
    ),
    "om": (
        "🏥 Tajaajiloota deeggarsaa mirkanaa'an barbaaduuf naannoo ykn magaalaa filadhu "
        "(bakki dahannoo iccitii dha; osoo hin deemin dura bilbili):"
    ),
    "ti": (
        "🏥 ዝተረጋገፁ ናይ ደገፍ ኣገልግሎታት ንምድላይ ክልል ወይ ከተማ ምረጹ (መዕቆቢ ቦታታት ብምስጢር ይተሓዙ፤ "
        "ቅድሚ ምኻድኩም ደውሉ)፦"
    ),
    "so": (
        "🏥 Dooro gobol ama magaalo si aad u raadiso adeegyada taageerada ee la xaqiijiyey "
        "(hoyga qarsoon lama shaaciyo; wac ka hor intaadan tegin):"
    ),
}

SERVICES_CATEGORY_PROMPT: dict[str, str] = {
    "en": "Region: {region}\nSelect service type:",
    "am": "ክልል፦ {region}\nየአገልግሎት ዓይነት ይምረጡ፦",
    "om": "Naannoo: {region}\nGosa tajaajilaa filadhu:",
    "ti": "ክልል፦ {region}\nዓይነት ኣገልግሎት ምረጹ፦",
    "so": "Gobolka: {region}\nDooro nooca adeegga:",
}

SERVICES_EMPTY_TEXT: dict[str, str] = {
    "en": (
        "No approved public listings matched {region}. Call 7711 (EWLA) for verified "
        "referral guidance."
    ),
    "am": "በ{region} ውስጥ የተረጋገጡ የህዝብ አገልግሎቶች አልተገኙም። ለተረጋገጠ መመሪያ 7711 (EWLA) ይደውሉ።",
    "om": (
        "{region} keessatti tarreen tajaajilaa mirkanaa'e hin argamne. Qajeelfamaaf "
        "7711 (EWLA) bilbili."
    ),
    "ti": "ኣብ {region} ዝተረጋገፁ ናይ ህዝቢ ኣገልግሎታት ኣይተረኽቡን። ንዝተረጋገፀ መምርሒ 7711 (EWLA) ደውሉ።",
    "so": "Lama helin xarumo la ansixiyey oo ku yaalla {region}. Wac 7711 (EWLA) si laguugu hago.",
}

LANGUAGE_PROMPT_TEXT = (
    "Choose your preferred language / ቋንቋዎን ይምረጡ / Afaan filadhu / ቋንቋ ምረጹ / Dooro luqadda:"
)

SERVICE_REGIONS: tuple[str, ...] = (
    "Addis Ababa",
    "Oromia",
    "Amhara",
    "Tigray",
    "Sidama",
    "Somali",
    "Dire Dawa",
)

SERVICE_REGION_LABELS: dict[str, dict[str, str]] = {
    "Addis Ababa": {
        "en": "Addis Ababa",
        "am": "አዲስ አበባ",
        "om": "Finfinnee",
        "ti": "ኣዲስ ኣበባ",
        "so": "Addis Ababa",
    },
    "Oromia": {
        "en": "Oromia",
        "am": "ኦሮሚያ",
        "om": "Oromiyaa",
        "ti": "ኦሮሚያ",
        "so": "Oromiya",
    },
    "Amhara": {
        "en": "Amhara",
        "am": "አማራ",
        "om": "Amaara",
        "ti": "ኣምሓራ",
        "so": "Axmaara",
    },
    "Tigray": {
        "en": "Tigray",
        "am": "ትግራይ",
        "om": "Tigraay",
        "ti": "ትግራይ",
        "so": "Tigray",
    },
    "Sidama": {
        "en": "Sidama",
        "am": "ሲዳማ",
        "om": "Sidaamaa",
        "ti": "ሲዳማ",
        "so": "Sidaama",
    },
    "Somali": {
        "en": "Somali",
        "am": "ሶማሌ",
        "om": "Soomaalee",
        "ti": "ሶማሊ",
        "so": "Soomaali",
    },
    "Dire Dawa": {
        "en": "Dire Dawa",
        "am": "ድሬዳዋ",
        "om": "Dirre Dhawaa",
        "ti": "ድሬዳዋ",
        "so": "Diridhaba",
    },
}

SERVICES_RESULT_HEADER: dict[str, str] = {
    "en": "🏥 Verified Support Services in {region} (call before you go):",
    "am": "🏥 በ{region} የተረጋገጡ የድጋፍ አገልግሎቶች (ከመሄድዎ በፊት ይደውሉ)፦",
    "om": "🏥 Tajaajiloota Deeggarsa Mirkanaa'an {region} keessatti (osoo hin deemin bilbilaa):",
    "ti": "🏥 ኣብ {region} ዝተረጋገፁ ኣገልግሎታት ደገፍ (ቅድሚ ምኻድኩም ደውሉ)፦",
    "so": "🏥 Adeegyada Taageerada ee La Xaqiijiyey ee {region} (wac intaadan tegin):",
}

SERVICES_CALL_BEFORE_GO: dict[str, str] = {
    "en": "Verified operational listing | Call before you go",
    "am": "የተረጋገጠ አገልግሎት | ከመሄድዎ በፊት ይደውሉ",
    "om": "Tajaajila mirkanaa'e | Osoo hin deemin bilbilaa",
    "ti": "ዝተረጋገፀ ኣገልግሎት | ቅድሚ ምኻድኩም ደውሉ",
    "so": "Xarun la xaqiijiyey | Wac intaadan tegin",
}

SERVICES_NO_PHONE: dict[str, str] = {
    "en": "No public phone listed (call 7711)",
    "am": "የሕዝብ ስልክ አልተዘረዘረም (7711 ይደውሉ)",
    "om": "Lakkoofsi bilbilaa hin galmoofne (7711 bilbilaa)",
    "ti": "ቁፅሪ ስልኪ ኣይተመዝገበን (7711 ደውሉ)",
    "so": "Lambarka taleefanka lama qorin (wac 7711)",
}


def region_label(region: str, lang: str) -> str:
    return (SERVICE_REGION_LABELS.get(region) or {}).get(lang) or region


def category_label(category: str, lang: str) -> str:
    for cat, labels in SERVICE_CATEGORIES:
        if cat == category:
            return pick_template(labels, lang)
    return category

SERVICE_CATEGORIES: tuple[tuple[str, dict[str, str]], ...] = (
    (
        "all",
        {
            "en": "All Support Services",
            "am": "ሁሉም የድጋፍ አገልግሎቶች",
            "om": "Tajaajila Deeggarsaa Hunda",
            "ti": "ኩሎም ናይ ደገፍ ኣገልግሎታት",
            "so": "Dhammaan Adeegyada Taageerada",
        },
    ),
    (
        "one_stop_center",
        {
            "en": "One-Stop Centers",
            "am": "አንድ-መስኮት ማዕከላት (OSC)",
            "om": "Wiirtuuwwan Tokkicha (OSC)",
            "ti": "One-Stop Centers",
            "so": "Xarumaha Hal-Stop (OSC)",
        },
    ),
    (
        "hospital",
        {
            "en": "Hospitals & Clinics",
            "am": "ሆስፒታሎች እና ክሊኒኮች",
            "om": "Hospitaalaa fi Kilinikoota",
            "ti": "ሆስፒታላትን ክሊኒካትን",
            "so": "Isbitaallada & Rugaha Caafimaadka",
        },
    ),
    (
        "legal_aid",
        {
            "en": "Legal Aid",
            "am": "የሕግ ድጋፍ",
            "om": "Gargaarsa Seeraa",
            "ti": "ሕጋዊ ደገፍ",
            "so": "Kaalmada Sharciga",
        },
    ),
    (
        "police_wcpu",
        {
            "en": "Police WCPU",
            "am": "የፖሊስ የሴቶችና ህፃናት ክፍል",
            "om": "Poolisii WCPU",
            "ti": "ፖሊስ ክፍሊ ደቂ ኣንስትዮን ህፃናትን",
            "so": "Booliska WCPU",
        },
    ),
)

_MENU_LABELS: dict[str, dict[str, str]] = {
    "language": {
        "en": "🌐 Change Language",
        "am": "🌐 ቋንቋ ቀይር / Language",
        "om": "🌐 Afaan Jijjiiri",
        "ti": "🌐 ቋንቋ ቀይር",
        "so": "🌐 Beddel Luqadda",
    },
    "emergency": {
        "en": "🚨 Emergency Hotlines",
        "am": "🚨 አስቸኳይ ስልኮች",
        "om": "🚨 Bilbila Hatattamaa",
        "ti": "🚨 ህፁፅ ስልክታት",
        "so": "🚨 Khadadka Degdegga",
    },
    "services": {
        "en": "🏥 Find Services",
        "am": "🏥 ማዕከላትን ፈልግ",
        "om": "🏥 Tajaajila Barbaadi",
        "ti": "🏥 ኣገልግሎታት ድለይ",
        "so": "🏥 Raadi Adeegyo",
    },
    "privacy": {
        "en": "🔒 Privacy & Delete Chat",
        "am": "🔒 ግላዊነት እና ማጥፋት",
        "om": "🔒 Iccitii fi Haquu",
        "ti": "🔒 ምስጢርን ምድምሳስን",
        "so": "🔒 Qarsoodiga & Tirtir",
    },
    "help": {
        "en": "❓ Help",
        "am": "❓ እርዳታ",
        "om": "❓ Gargaarsa",
        "ti": "❓ ሓገዝ",
        "so": "❓ Caawimaad",
    },
}


def pick_template(mapping: dict[str, str], lang: str) -> str:
    return mapping.get(lang) or mapping["en"]


def language_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("አማርኛ (Amharic)", callback_data="lang:am"),
                InlineKeyboardButton("English", callback_data="lang:en"),
            ],
            [
                InlineKeyboardButton("Afaan Oromoo", callback_data="lang:om"),
                InlineKeyboardButton("ትግርኛ (Tigrinya)", callback_data="lang:ti"),
                InlineKeyboardButton("Soomaali", callback_data="lang:so"),
            ],
        ]
    )


def main_menu_keyboard(lang: SupportedLang) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    pick_template(_MENU_LABELS["language"], lang),
                    callback_data="menu:language",
                )
            ],
            [
                InlineKeyboardButton(
                    pick_template(_MENU_LABELS["emergency"], lang),
                    callback_data="menu:emergency",
                ),
                InlineKeyboardButton(
                    pick_template(_MENU_LABELS["services"], lang),
                    callback_data="menu:services",
                ),
            ],
            [
                InlineKeyboardButton(
                    pick_template(_MENU_LABELS["privacy"], lang),
                    callback_data="menu:privacy",
                ),
                InlineKeyboardButton(
                    pick_template(_MENU_LABELS["help"], lang),
                    callback_data="menu:help",
                ),
            ],
        ]
    )


def region_keyboard(lang: str = "en") -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(region_label(r, lang), callback_data=f"svc_reg:{r}")
            for r in SERVICE_REGIONS[i : i + 2]
        ]
        for i in range(0, len(SERVICE_REGIONS), 2)
    ]
    return InlineKeyboardMarkup(rows)


def category_keyboard(region: str, lang: str = "en") -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(
                pick_template(labels, lang),
                callback_data=f"svc_cat:{region}:{cat}",
            )
        ]
        for cat, labels in SERVICE_CATEGORIES
    ]
    return InlineKeyboardMarkup(rows)


def split_telegram_message(text: str, max_len: int = TELEGRAM_MAX_LEN) -> list[str]:
    """Split long replies safely on paragraph/sentence/word boundaries (TG-9)."""
    clean = (text or "").strip()
    if not clean:
        return []
    if len(clean) <= max_len:
        return [clean]

    chunks: list[str] = []
    remaining = clean
    while len(remaining) > max_len:
        window = remaining[:max_len]
        split_at = -1
        for sep in ("\n\n", "\n", "። ", ". ", "? ", "! ", " "):
            idx = window.rfind(sep)
            if idx >= max_len // 3:
                split_at = idx + len(sep)
                break
        if split_at <= 0:
            split_at = max_len
        part = remaining[:split_at].strip()
        if part:
            chunks.append(part)
        remaining = remaining[split_at:].strip()
    if remaining:
        chunks.append(remaining)
    return chunks


def strip_markdown_for_telegram(text: str) -> str:
    """Remove raw markdown markers (**bold**, *italic*, headings, backticks) for plain-text readability."""
    cleaned = re.sub(r"\*\*(.+?)\*\*", r"\1", text or "")
    cleaned = re.sub(r"__(.+?)__", r"\1", cleaned)
    cleaned = re.sub(r"`([^`]+)`", r"\1", cleaned)
    cleaned = re.sub(r"(?m)^#{1,6}\s+", "", cleaned)
    cleaned = cleaned.replace("**", "")
    return cleaned.strip()


def format_rag_reply_for_telegram(
    *,
    reply: str,
    citations: list,
    disclaimer: str = "",
) -> str:
    """Format plain-text reply + concise source titles without raw markdown or repeated intro."""
    clean_reply = strip_markdown_for_telegram(reply)
    parts = [clean_reply]
    if citations:
        titles = []
        for c in citations[:3]:
            title = getattr(c, "title", None) or (c.get("title") if isinstance(c, dict) else None)
            if title and title not in titles:
                titles.append(title)
        if titles:
            parts.append("📚 Sources: " + " | ".join(titles))
    if disclaimer and disclaimer not in clean_reply:
        parts.append(f"ℹ️ {strip_markdown_for_telegram(disclaimer)}")
    return "\n\n".join(p for p in parts if p)


__all__ = [
    "CLEAR_TEXT",
    "EMERGENCY_BLOCK",
    "HELP_TEXT",
    "LANGUAGE_PROMPT_TEXT",
    "PRIVACY_TEXT",
    "SERVICES_CALL_BEFORE_GO",
    "SERVICES_CATEGORY_PROMPT",
    "SERVICES_EMPTY_TEXT",
    "SERVICES_NO_PHONE",
    "SERVICES_REGION_PROMPT",
    "SERVICES_RESULT_HEADER",
    "SERVICE_BUSY_TEXT",
    "START_INTRO",
    "TELEGRAM_MAX_LEN",
    "UNSUPPORTED_MEDIA_TEXT",
    "VOICE_RETRY_TEXT",
    "category_keyboard",
    "category_label",
    "format_rag_reply_for_telegram",
    "get_disclaimer",
    "language_keyboard",
    "main_menu_keyboard",
    "pick_template",
    "region_keyboard",
    "region_label",
    "split_telegram_message",
]
