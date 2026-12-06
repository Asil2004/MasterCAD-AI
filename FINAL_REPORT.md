# MasterCAD AI — yakuniy hisobot (ochiq kodli loyihaga aylantirish)

Sana: 2026-12-06 · Repo: `D:\antigravity\solidworks AI\mastercad-ai` (lokal git, `main`, push qilinmagan)

## 1. Nima qilindi

* **Yangi, toza repo.** Asl `MasterCAD_AI/` papkasida shaxsiy ma'lumotlar (biznes eslatmalari, loglar, foydalanuvchi
  chizmalari, zaxiralar) bor. Bundan tashqari, u faqat Gemini + SolidWorks'li bitta kompyuterda ishlaydi. Shuning
  uchun ochiq loyiha alohida papkada noldan, asl loyihaning sinalgan g'oyalari asosida qurildi (DECISIONS D1).
  Asl papkada hech narsa o'chirilmadi va o'zgartirilmadi.
* **Paket `mastercad-ai`** (`src/mastercad/`):
  * `core` — CAD'ga bog'liq bo'lmagan oraliq model (IR v1.0, pydantic): parametrlar, eskizlar (line/arc/circle),
    extrude/cut/revolve, cheklovlar. JSON Schema: `docs/schema.json`.
  * `parsers/dxf` — LLM'siz DXF o'qish: konturlarni zanjirlash, polyline bulge, birliklar, aylanma detalni aniqlash,
    `NAME=value` matnlarni parametrga aylantirish, boshqa ko'rinishlarni chetlab o'tish, `--layer`.
  * `parsers/vision` — PDF/rasm uchun prompt, JSON ajratish va tuzatish prompti.
  * `agent` — almashtiriladigan provayderlar (Gemini, Claude, Mock). Kalitlar faqat `.env`/muhitdan olinadi.
    Ish sikli: parse → validate → build → check → repair (ko'pi bilan 3 urinish).
  * `backends/cadquery` — asosiy backend, istalgan OS'da ishlaydi; STEP, STL, BREP chiqaradi.
  * `backends/solidworks` — pywin32 COM orqali; testlar soxta (fake) COM obyekt bilan ishlaydi.
  * CLI: `mastercad convert drawing.dxf --backend cadquery -o model.step`, shuningdek `parse` va `schema`.
* **Ochiq kod fayllari:**
  * README: inglizcha, o'zbekcha bo'lim, Mermaid diagramma, roadmap, natijalar jadvali va SVG preview'lar.
  * LICENSE (MIT), CONTRIBUTING, CODE_OF_CONDUCT, SECURITY.
  * `.github`: bug va feature issue shablonlari, PR shabloni, CI.
  * `docs/`: IR sxemasi, DXF qoidalari, yangi backend qo'shish qo'llanmasi.
  * `GOOD_FIRST_ISSUES.md` (10 ta vazifa), `.gitignore`, `.env.example`.
* **Sifat:**
  * 64 ta test o'tadi. CadQuery o'rnatilmagan muhitda 49 tasi o'tadi, 3 tasi o'tkazib yuboriladi.
  * `ruff check` toza.
  * `python -m build` va `twine check` — PASSED.
  * CI matritsasi: Ubuntu va Windows, Python 3.10 va 3.12, hamda CadQuery'siz "core-only" job.
  * Commit'lar: 7 ta, bosqichma-bosqich.

## 2. `examples/` dagi chizmalar haqiqatan STEP'ga aylandimi? — Ha

| Chizma | CadQuery hajmi | Qo'lda hisob | SolidWorks 2025 hajmi |
|---|---|---|---|
| flange.dxf | 113 794.8 mm³ | 113 794.8 | 113 794.8 |
| bracket.dxf | 44 067.1 mm³ | 44 067.1 | 44 067.1 |
| shaft.dxf (revolve) | 128 132.0 mm³ | ≈128 132 (faskalar bilan) | 128 132.0 |
| mounting_plate.dxf | 83 158.1 mm³ | 83 158.1 | 83 158.1 |

* STEP fayllar `examples/output/` papkasida turibdi.
* Test qayta import qilib hajmni tekshiradi.
* SolidWorks'da qurilgan SLDPRT/STEP nusxalar faqat tekshiruv uchun scratchpad papkasida saqlandi, repo'ga
  qo'shilmadi.

**Haqiqiy SolidWorks sinovi 3 ta xatoni topdi** (mock testlar ularni ko'rsata olmagan edi):
1. Kech bog'langan COM'da argumentsiz metodlar xususiyat (property) sifatida keladi.
2. `Add2(..., Solve=True)` doim -1 qaytaradi.
3. `thickness` nomi SolidWorks tenglamalarida band; bunday nomlarga `mc_` prefiksi qo'shiladi.

Uchalasi ham tuzatildi va soxta COM obyektga qo'shildi, endi CI ularni nazorat qiladi.

## 3. Nima qoldi

* **Hal bo'lmagan masala** (3 urinishdan keyin to'xtatildi, PROGRESS.md'da batafsil):
  * SolidWorks'da global o'zgaruvchilar va o'lchamga bog'lovchi tenglama yaratiladi va to'g'ri qiymat beradi.
  * Lekin o'zgaruvchini **API orqali** o'zgartirganda model qayta qurilmadi.
  * Keyingi qadam: SolidWorks UI'dagi Equations oynasida qo'lda sinash.
* **Demo GIF:** `docs/media/demo.gif` — joyi tayyor, o'zi hali yo'q.
* **Vision LLM bilan haqiqiy skanerlangan chizma** sinalmadi. Sabab: sizning API kalitingizdan foydalanmaslik
  qoidasi. Bu yo'l mock provayder bilan to'liq test qilingan.
* **Roadmap (planned):**
  * DIMENSION'larni parametr sifatida o'qish;
  * fillet, chamfer, rezba, pattern, ko'r cho'ntaklar;
  * ko'p ko'rinishli DXF;
  * FreeCAD backend;
  * benchmark to'plami.
* **SolidWorks'da ochiq qolgan hujjatlar.** Tekshiruv paytida bir nechta yangi detal ochildi (flange, bracket,
  shaft, mounting_plate, flange2, flange3 va bitta bo'sh detal). Ularni yopmadim, xohlasangiz o'zingiz yoping.
  Asl `MasterCAD_AI` loyihasiga tegishli hujjatlarga tegilmadi.

## 4. Muhim qarorlar (DECISIONS.md'dan)

* **D1:** asl papka o'rniga yangi toza repo — maxfiylik va har qanday OS'da ishlashi uchun.
* **D2:** asosiy backend CadQuery — ochiq, pip orqali o'rnatiladi, STEP chiqaradi; CI'da haqiqiy qattiq jism quriladi.
* **D3:** IR pydantic'da — validatsiya xatolari LLM'ga qaytariladi, JSON Schema avtomatik.
* **D5:** o'lchamlar `"$nom"` havolali parametrlar. SolidWorks'da ular global o'zgaruvchi va tenglamaga aylanadi.
* **D6:** DXF uchun aniq, hujjatlashtirilgan qoidalar (taxmin emas).
* **D7:** LLM provayderlari bitta kichik interfeys orqali ishlaydi, kalitlar faqat `.env`'dan olinadi.
* **D8:** agent siklida urinishlar soni cheklangan (3).
* **D11 va D12:** haqiqiy SolidWorks'da topilgan xatti-harakatlar soxta COM obyektga ham qo'shildi;
  band nomlarga `mc_` prefiksi qo'shiladi.

## 5. Siz bajaradigan buyruqlar

Avval README, `pyproject.toml` va `.github/ISSUE_TEMPLATE/config.yml` ichidagi `OWNER` so'zini o'z GitHub
login'ingizga almashtiring (masalan, `asilbek-dev`):

```powershell
cd "D:\antigravity\solidworks AI\mastercad-ai"
$owner = "SIZNING_LOGIN"
foreach ($f in "README.md","pyproject.toml",".github\ISSUE_TEMPLATE\config.yml") { (Get-Content $f -Raw) -replace "OWNER",$owner | Set-Content $f -Encoding utf8 -NoNewline }
git commit -am "Set repository owner in links"
```

GitHub repo yaratish va push (`gh` CLI login qilingan bo'lishi kerak: `gh auth login`):

```powershell
gh repo create mastercad-ai --public --source . --remote origin --description "Turn 2D engineering drawings (DXF, PDF, images) into parametric 3D CAD models - CadQuery or SolidWorks"
git push -u origin main
gh repo edit --add-topic cad --add-topic dxf --add-topic step --add-topic cadquery --add-topic solidworks --add-topic llm --add-topic mechanical-engineering
gh api -X PUT "repos/$owner/mastercad-ai/private-vulnerability-reporting"
git tag v0.1.0
git push origin v0.1.0
```

PyPI'ga yuklash (`mastercad-ai` nomi 2026-12-06 holatida bo'sh). Avval TestPyPI'da sinab ko'ring; token so'raladi —
uni hech qayerga yozmang:

```powershell
Remove-Item -Recurse -Force dist -ErrorAction SilentlyContinue
.venv\Scripts\python -m build
.venv\Scripts\python -m twine check dist/*
.venv\Scripts\python -m twine upload --repository testpypi dist/*
.venv\Scripts\python -m twine upload dist/*
```

Push'dan keyin GitHub'da quyidagilarni qiling:
* Actions'da CI yashil bo'lganini tekshiring.
* `GOOD_FIRST_ISSUES.md` dagi 10 vazifani `good first issue` yorlig'i bilan issue sifatida oching.

## 6. Claude for Open Source arizasi uchun qoralama (inglizcha)

> MasterCAD AI is an open-source tool that turns 2D engineering drawings — DXF files, PDFs and scanned images — into
> parametric 3D CAD models, built either in the free CadQuery kernel or in SolidWorks. Every machine shop,
> university lab and repair workshop in developing industrial regions still depends on thousands of legacy paper and
> 2D drawings that must be re-modelled by hand before parts can be machined, simulated or 3D-printed, and that
> manual work is slow and error-prone. The project combines a deterministic DXF pipeline that needs no AI at all
> with a vision-LLM agent that reads scanned drawings, validates its own output against a typed intermediate model
> and repairs it from concrete CAD build errors. Because the core is CAD-independent, open (MIT) and tested on
> Linux and Windows without licences or API keys, students and engineers can extend it with new parsers and
> backends. It was started by a mining-and-technology university student in Uzbekistan and submitted to the national
> "Most Innovative Idea" competition, and it aims to bring practical AI-assisted design tools to engineering
> communities that cannot afford commercial reverse-engineering software. Claude would help us improve drawing
> understanding, review contributions and grow a contributor community around reliable, verifiable CAD automation.
