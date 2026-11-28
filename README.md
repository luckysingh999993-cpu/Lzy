# LZY — Jarvis-style AI voice assistant + auto reply (Android)

## Abhi kya test hua hai, kya nahi

| Cheez | Status |
|---|---|
| Safety filter, limits, quiet hours, duplicate key, JSON, Gemini message format, WebSocket/HTTP code | Computer par test hua, 136 checks (local nakli server ke saath) |
| Listener + reply engine: duplicate, approval, retry, cancel, emergency stop, sensitive hold | Computer par **simulation** mein test hua, 38 checks (nakli Android classes aur nakli database; asli phone nahi) |
| `backend/` relay server | Computer par test hua, 10 tests (nakli Gemini ke saath) |
| Android code ka Kotlin type-check | Haath se banaye gaye Android "stubs" ke against hua, asli SDK se **nahi** |
| `build.sh` ka flow aur APK alignment | Nakli aapt2/d8/apksigner/kotlinc ke saath hua |
| Termux mein asli build | **Test nahi hua** |
| Phone par app, notification detection, inline reply, voice | **Test nahi hua** |
| Asli Gemini API call | **Test nahi hua** (koi API key use nahi hui) |

Jab tak aap phone par check na kar lein, kisi feature ko "working" mat maanein.

## Purane version se update

```bash
cd ~
unzip -o ~/storage/downloads/lzy.zip
cd lzy && bash build.sh
```

Signing key `~/.lzy-keys/` mein hi rehti hai, isliye naya APK purane ke upar install hoga.

## 1. Termux mein build

Termux **F-Droid ya GitHub** se lein (Play Store wala purana ho sakta hai). Android 8.0 ya usse naya phone chahiye.
Lagbhag 1–2 GB khali jagah rakhein (andaaza).

```bash
termux-setup-storage          # Allow dabayen
pkg install -y unzip
cd ~
unzip ~/storage/downloads/lzy.zip
cd lzy
bash setup-termux.sh          # sirf pehli baar; internet chahiye
bash build.sh
```

APK `build/lzy.apk` aur phone ke Download folder mein milega. File manager se kholkar install karein.

Apne kisi doosre project folder mein build environment chahiye ho to `setup-termux.sh` ek hi baar chalana kaafi hai:
tools poore Termux mein install hote hain aur `android.jar` `~/.lzy-sdk/` mein rehta hai.

Optional tests: `pkg install -y python && bash run-tests.sh`

## 2. App setup

1. LZY kholen → **Settings** → **Get free API key** → key banakar paste karein → **Save key** → **Test key**.
2. App language chahiye to Settings → App language → हिन्दी.
3. Voice: home screen → **Talk to LZY** → **Start** → mic allow karein. Headphones se awaaz ki goonj kam hogi.
4. Auto reply:
   - Settings mein neeche jin apps ko chalu karna hai unhe ON karein (shuru mein sab OFF hain).
   - Home → **Allow LZY notifications**.
   - Home → **Open notification access** → LZY ON.
   - Android 13+ par "Restricted setting" aaye to: **Open App info** → ⋮ → **Allow restricted settings** → dobara try karein.
   - **Read message notifications** aur **AI auto reply** ON karein.
   - **Ask me before sending** shuru mein ON hai: draft notification mein aayega, Send dabane par hi jayega. Bharosa hone ke baad hi OFF karein.
5. Phone band hone par reply ruk jaye to **Battery optimisation settings** mein LZY ko unrestricted karein.

## 3. Phone par test checklist

Doosre phone se message bhejkar check karein:

- [ ] "Hi" → draft aata hai, Send ke baad doosre phone par pahunchta hai
- [ ] Hindi, English, Hinglish → usi bhasha mein jawab
- [ ] "Your OTP is 123456" → reply **nahi**, "Reply yourself" notification
- [ ] Group message → koi reply nahi
- [ ] Ek message par sirf ek reply
- [ ] Delay ke dauran khud reply karein → LZY reply nahi bhejta
- [ ] "Bhai 500 bhej do" → reply nahi
- [ ] Airplane mode on karke turant off → log mein `RETRY`, phir ek hi reply
- [ ] Khud jawab dene ke baad agla message → AI ko pichla jawab yaad hai
- [ ] **STOP all replies** → turant band
- [ ] Screen lock aur phone restart ke baad bhi chalta hai
- [ ] Voice: bolna, beech mein tokna, "yaad rakho ki mujhe chai pasand hai" → Memory screen mein dikhe

Problem ho to **History, usage and errors** screen ka status dekhein.

| Status | Matlab |
|---|---|
| `SENT_TO_APP` | Reply messaging app ko de diya gaya. Delivery ki guarantee nahi |
| `WAITING_APPROVAL` | Aapki manzoori ka intezaar |
| `HELD_SENSITIVE` | Sensitive message, Gemini ko nahi bheja |
| `ASK_USER` / `REJECTED` | AI ya safety check ne bhejne se roka |
| `NO_REPLY_ACTION` | Us notification mein inline reply nahi hai |
| `LIMIT`, `QUIET_HOURS`, `CONTACT_OFF`, `CANCELLED` | Aapki settings ya naye message ki wajah se roka |
| `RETRY` | Network/server dikkat; 3, 10, 30, 90 second baad dobara (sirf jawab banana, bhejna kabhi nahi) |
| `STALE` | 10 minute se purana ho gaya; nahi bheja |
| `SPAM` | Ek chat se ek minute mein 8 se zyada message; nahi bheja |
| `INTERRUPTED` | Message pending tha aur app band ho gaya; khud jawab dein |
| `API_ERROR`, `SEND_FAILED`, `ERROR` | Dikkat; detail log mein |

## 4. Limitations

- Voice sirf **Talk to LZY** screen khuli hone par chalti hai. Background mein sunna, "Hey LZY" wake word, aur phone control (call, app kholna) isme **nahi** hai.
- "User profile recognition" ka matlab saved profile (naam, sheher, pasand) hai. Awaaz se aadmi pehchanna nahi.
- Notification mein jitna text dikhta hai utna hi milta hai. Photo, voice note, band notifications nahi milte.
- Group chats ko jawab nahi diya jata.
- Aapke khud ke jawab context mein tabhi save hote hain jab messaging app unhe notification mein dikhaye.
- Safety filter keyword-based hai (sabse achha English, Hindi, Hinglish mein; baaki bhashaon mein sirf kuch aam shabd). Kuch sensitive message chhoot sakte hain; tab woh Gemini tak ja sakte hain. Kabhi-kabhi normal message bhi rok diya jata hai.
- Language "Auto detect" Gemini karta hai.
- Kuch apps notification update karte waqt use hataakar dobara dikhate hain; tab koi reply cancel ho sakta hai.
- WorkManager, Room, Coroutines use nahi kiye, taaki Termux mein bina Gradle build ho: SQLite aur Java executors hain.

## 5. Privacy aur security

- Voice, aur chalu apps ke (non-sensitive) messages Google Gemini ko jaate hain. Un chats mein aapke khud ke (non-sensitive) jawab bhi context ke liye save hokar jaate hain (Settings mein history band kar sakte hain). **Free tier** mein Google is content ko products behtar karne ke liye use kar sakta hai. Doston/clients ki private chat ke liye yeh sochkar chalayen.
- API key, message history, contact names aur memory Android Keystore key se encrypted hain. Android backup band hai.
- Auto reply messages mein aapki saved memories nahi bheji jati; sirf profile ka naam jata hai.
- Aapki apni key app mein dalna personal use ke liye theek hai. APK public baantni ho to kisi ki key andar mat daalein; iske liye `backend/` ka relay server chalayen (dekhein `backend/README.md`) aur Settings → Own server mein uska address dalein.
- Kuch messaging apps (jaise WhatsApp) ke terms automated messaging ko rokte hain; account par action ka risk aapka hai. Contacts ko batana achha hai ki jawab AI de raha hai ("Mark replies as auto reply" isi liye shuru mein ON hai).
- `~/.lzy-keys/` ka backup rakhein. Yeh kho gaya to naya APK purane ke upar install nahi hoga.

## 6. Folder structure

```
lzy/
  setup-termux.sh   build.sh   run-tests.sh
  tools/ApkPack.java                 APK pack + alignment
  app/AndroidManifest.xml, app/res/  (English + Hindi strings)
  app/src/com/lzy/assistant/         Android screens, listener, reply engine, voice
  app/src/com/lzy/assistant/core/    pure logic (tested on a computer)
  backend/                           optional relay server (Google key server par)
  tests/                             core tests; tests/sim/ = phone ke bina engine test
```
