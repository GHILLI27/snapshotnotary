# Snapshot Notary v2 - steward பிழை சரிசெய்தல் (புதிய படிகள்)

Steward சொன்னது: `Sale is final.` ன்னு கொடுத்தா, பக்கத்துல `The resale is final.` இருந்தாலும் ஏத்துக்கிட்டது. v2-ல **முழு வாக்கியம் மட்டும்** ஏத்துக்கும்.

## V2-1 - புது test பக்கங்கள் deploy
```
cd D:\SnapshotNotary\demo_site
powershell -ExecutionPolicy Bypass -File .\swap.ps1 good
```
இப்ப `https://snapnotary-pages.vercel.app/sale.html` ("Sale is final.") மற்றும் `.../resale.html` ("The resale is final.") ரெண்டும் இருக்கணும்.

## V2-2 - புது contract deploy (Studio)
`D:\SnapshotNotary\contract\snapshot_notary.py` ஃபைலை மறுபடி load பண்ணி: DEMO (`true`) மற்றும் LIVE (`false`) ரெண்டும் புதுசா deploy. பழைய address-கள் இனி பயன்படாது.

## V2-3 - config.js
`snapshotnotary-site\config.js`-ல புது ரெண்டு address-ஐ போடுங்க. பிறகு `cd D:\SnapshotNotary\snapshotnotary-site` மற்றும் `vercel deploy --prod --yes`.

## V2-4 - புது Studio tests (DEMO)
| Test | செய்ய வேண்டியது | வர வேண்டிய முடிவு |
| --- | --- | --- |
| **G** (steward-ன் test) | `create_snapshot` url = `https://snapnotary-pages.vercel.app/resale.html`, quote = `Sale is final.` பிறகு `get_last_result` | `QUOTE_NOT_FOUND`, `get_count` = 0 |
| **H** | `create_snapshot` url = `https://snapnotary-pages.vercel.app/sale.html`, quote = `Sale is final.` பிறகு `get_last_result` | `CREATED:0` |
| **I** | `create_snapshot` url = `https://snapnotary-pages.vercel.app/promise.html`, quote = `Team tokens are locked for two years` (கடைசி புள்ளி இல்லாம) | `CREATED:1` |
| **J** | `create_snapshot` மறுபடி I-ல் உள்ள அதே மதிப்புகள் | `ALREADY_FILED:1` |
| **K** | `create_snapshot` url = `https://snapnotary-pages.vercel.app/promise.html`, quote = `tokens are locked for two years.` | `QUOTE_NOT_FOUND` (இது வாக்கியத்தின் பாதி) |

பழைய tests A முதல் F2 வரை மறுபடி செய்ய வேண்டாம். அவை ஏற்கனவே பழைய contract-ல நிரூபிச்சாச்சு. v2 அவற்றின் விதிகளை மாத்தல. அந்த விதிகள் 84 offline சோதனைகளில் pass ஆச்சு.

ஒவ்வொரு test-க்கும் screenshot: `G_resale_rejected.png`, `H_sale_created.png`, `I_created.png`, `J_already_filed.png`, `K_partial_rejected.png`.

---

# Snapshot Notary - தமிழ் வழிகாட்டி

ஒவ்வொரு படியா செய்யுங்க. ஒரு படி முடிஞ்சதும் அடுத்தது. Studio-ல string மதிப்புகளை **quotes இல்லாம** போடுங்க (Studio தானே சேர்த்துக்கும்).

## படி 1 - Zip-ஐ திறக்கணும்
1. `SnapshotNotary.zip`-ஐ `D:\`-ல extract பண்ணுங்க. இப்ப `D:\SnapshotNotary` இருக்கணும்.
2. உள்ளே `contract`, `snapshotnotary-site`, `demo_site`, `tests`, `evidence` ஃபோல்டர்கள் இருக்கும்.

## படி 2 - Test பக்கம் (Vercel)
PowerShell திறந்து:
```
cd D:\SnapshotNotary\demo_site
.\swap.ps1 good
```
முடிவுல ஒரு லிங்க் வரும் (எ.கா. `https://snapnotary-pages-xxxx.vercel.app`). அதுக்கு பின்னாடி `/promise.html` சேர்த்து ப்ரவுசர்ல திறங்க. "Team tokens are locked for two years." ன்னு தெரியணும். இந்த முழு லிங்கை (`.../promise.html`) குறிச்சு வச்சுக்குங்க. இதுதான் **TESTURL**.

## படி 3 - Contract deploy (GenLayer Studio)
1. studio.genlayer.com திறந்து `D:\SnapshotNotary\contract\snapshot_notary.py` ஃபைலை load பண்ணுங்க.
2. **DEMO** deploy: constructor `demo_mode` = `true`. Address-ஐ குறிச்சுக்கோங்க.
3. **LIVE** deploy (மறுபடி அதே ஃபைல்): `demo_mode` = `false`. Address-ஐ குறிச்சுக்கோங்க.

## படி 4 - வெப்சைட்டுல address போடணும்
`D:\SnapshotNotary\snapshotnotary-site\config.js` திறந்து `demo: ""` மற்றும் `live: ""` quotes உள்ள ரெண்டு address-ஐ போடுங்க. சேவ் பண்ணுங்க.

## படி 5 - Studio tests (DEMO contract-ல மட்டும்)
உங்க Studio account address-ஐ **ME** ன்னு வச்சுக்கோங்க. Quote வாக்கியம்: `Team tokens are locked for two years.`

| Test | செய்ய வேண்டியது | வர வேண்டிய முடிவு |
| --- | --- | --- |
| **A** | `create_snapshot` url = TESTURL, quote = `Team tokens are locked for two years.` பிறகு `get_last_result` (address = ME) | `CREATED:0` |
| **B** | `create_snapshot` url = TESTURL, quote = `Team tokens are locked for ten years.` பிறகு `get_last_result` | `QUOTE_NOT_FOUND`. `get_count` இன்னும் 1 |
| **C** | `verify_snapshot` id = `0`. பிறகு `get_last_result`, `get_snapshot` id = `0` | `SAME`, `same_count` 1 |
| **D** | `create_snapshot` url = `https://no-such-site-snapnotary-12345.invalid/x`, quote = `Team tokens are locked for two years.` பிறகு `get_last_result` | `RETRY_UNREADABLE` (இல்லன்னா `QUOTE_NOT_FOUND` வந்தாலும் சரி. folder உருவாகாம `get_count` 1-ஆவே இருக்கணும்) |
| **E1** | PowerShell: `cd D:\SnapshotNotary\demo_site` பிறகு `.\swap.ps1 changed`. TESTURL-ஐ ப்ரவுசர்ல திறந்து "six months" ன்னு மாறியிருக்கான்னு பாருங்க. பிறகு `verify_snapshot` id = `0` | `SUSPECT_STRIKE_1`, status `SUSPECT` |
| **E2** | உடனே மறுபடி `verify_snapshot` id = `0` | `SUSPECT_WAIT_BEFORE_SECOND_CHECK` (strikes இன்னும் 1) |
| **F** | **2 நிமிஷம்+ காத்திருங்க**. `verify_snapshot` id = `0` | `CHANGED`, status `CHANGED` |
| **F2** | மறுபடி `verify_snapshot` id = `0` | fail ஆகணும், `ALREADY_CHANGED` |

ஒவ்வொரு test-க்கும் ஒரு screenshot எடுத்து `D:\SnapshotNotary\evidence` ஃபோல்டர்ல `A_...png`, `B_...png` ன்னு பேரோட சேவ் பண்ணுங்க.

## படி 6 - வெப்சைட் test (DEMO contract)
1. `.\swap.ps1 good` (demo_site-ல) ஓட்டி பக்கத்தை "good" ஆக்குங்க.
2. வெப்சைட்டை Vercel-ல போடுங்க:
```
cd D:\SnapshotNotary\snapshotnotary-site
vercel deploy --prod --yes
```
3. வெப்சைட் திறந்து **Connect wallet**, wallet தேர்வு. மேல் வலது சதுரம் டைமரா ஓடணும். முடிஞ்சதும் **Transaction Success** வரணும்.
4. "File this folder" - TESTURL + quote. "Folder 1 is filed" வரணும்.
5. Folder-ஐ திறந்து **Check now** - பச்சை **SAME** stamp.
6. இதுக்கு screenshots `evidence`-ல போடுங்க (`site_1_timer.png`, `site_2_success.png`, `site_3_stamp.png`).

## படி 7 - GitHub
1. https://github.com/new -ல GHILLI27 account-ல **snapshotnotary** ன்னு காலி repo உருவாக்குங்க.
2. PowerShell: `cd D:\SnapshotNotary` பிறகு `.\publish.ps1`

## படி 8 - Portal submission (Projects)
Submission notes (இதை உங்க வார்த்தையில மாத்திக்கலாம், 600 எழுத்துக்குள்):
```
Snapshot Notary lets anyone pin one sentence from a public web page. Validators open the page and file it only if the sentence is really there. Later anyone can re-check: SAME, or CHANGED after two checks apart in time. A page that cannot be opened is never a penalty. Use: connect wallet, paste a link and a sentence, press File, then Check now. Demo and live contract addresses, tests and screenshots are in the repo.
```
Links: GitHub repo, வெப்சைட் (Vercel), இரண்டு contract address Explorer links, X post, YouTube demo video (இருந்தா).
