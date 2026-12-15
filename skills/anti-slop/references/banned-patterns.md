# Banned Vocabulary, Patterns & Rewrite Recipes (English & Korean)

---

## Part 1: English AI Tells & Recipes

### 1.1 Tier 1 Structural Tells (Act on 1 Sighting)

| Pattern | Tell / Watch For | Fix |
|---|---|---|
| Negative parallelism | `It's not just X; it's Y`, `not only X, but also Y` (ornamental), `This does not mean X. It means Y.` | State Y directly unless X corrects an active reader misconception. |
| Copula avoidance | `stands as a`, `serves as a`, `represents a`, `embodies`, `acts as a`, `boasts` | Replace with plain `is`, `are`, `has`, or a specific verb. |
| Shallow `-ing` tail | `..., highlighting its importance`, `..., reflecting a broader shift`, `..., underscoring` | Cut the participle clause or supply a concrete causal link. |
| False range | `from X to Y` where endpoints are non-scalar (`from startups to global enterprises`) | Name the actual group or scope directly. |
| Borrowed authority | `Observers note`, `Experts agree`, `Critics argue`, `Studies show` (no source) | Cite the actual source or state the claim directly as your observation. |

### 1.2 Overused English AI Vocabulary

Avoid these words completely unless quoting a source or naming a domain term (e.g., a literal textile `tapestry`):

- **Verbs:** `delve` (use *read, examine*), `underscore` (use *show*), `foster` (use *encourage, support*), `leverage` (use *use*), `utilize` (use *use*), `commence` (use *start*), `facilitate` (use *help, enable*), `bolster` (use *strengthen*), `garner` (use *get, win*), `encompass` (use *include*), `spearheading` (use *leading*), `showcasing` (use *showing*), `revolutionize` (use *change*), `navigate` (figurative; use *handle, work through*).
- **Nouns & Metaphors:** `landscape` (figurative); the checker covers the rest of this vocabulary.

### 1.3 English Rhythm, Scaffolding & Formatting

- **Forced triads:** Replace mechanical 3-item adjective strings (`fast, secure, and scalable`) with 1–2 concrete facts (`runs in 12 ms with TLS`).
- **Compulsory recap:** Cut `In conclusion,`, `To summarize,`, `Overall,`, `At the end of the day,`, `The bottom line is`.
- **Formatting tells:**
  - Maximum 1–2 em dashes (`—`) per document; use commas, parentheses, or split sentences instead.
  - Never format every bullet as `- **Bold Lead-In**: explanation` (bold-bullet soup).
  - Avoid decorative emojis in technical prose or reports (`✅ 🚀 💡 ⚠️ 📊 ✨ 🎯`).

---

## Part 2: Korean AI Tells & Recipes (한국어 패턴 및 처방)

### 2.1 번역투 변환표 (Category A & PE1–PE15)

| 원문 패턴 (AI 번역투) | 처방 (자연스러운 한국어) | 비고 |
|---|---|---|
| `X에 대해 논의한다` (문단 3회+ 밀집 시) | `X를 논의한다` / `X를 다룬다` | 고립 사용은 허용 |
| `X에 있어(서)` | `X에서` / `X를 볼 때` / `X에서는` | 1회 등장도 교정 (S1) |
| `X와 관련하여 / 관련된` | `X에` / `X에는` / `X의` | — |
| `X에 기반하여 / 바탕으로` (남발) | `X로` / `X를 근거로` / `X를 보고` | — |
| `이 결과는 ~을 보여준다/제공한다/도모한다` | `이 결과를 보면 ~이다` / `~를 돕는다` | 무생물 주어 + 만능 동사 해체 |
| 3어절+ 좌향 수식 관형절 | 문장 분리 또는 후치 동격절 | — |
| 불필요한 `그 / 그녀 / 그것 / 이는` | 생략(영형 대명사) 또는 선행 명사 직접 지시 | 2문장 앞 선행 후보 불명확 시 명사 복원 |
| `~은 명확하다 / 분명하다` | 평가 술어 제거 후 명제 단언 (확신 부사 유지) | `앞에서 보았듯 ~이다` |

### 2.2 구조·결산 공식 해체 (Categories B, C, D)

- **대칭 대구 해체 (C-8):** `A가 아니라 B`, `A는 X이고 B는 Y다` 연속 사용을 비대칭 단언으로 푼다 (문서 내 효과적인 대구 1개까지는 허용).
  - 예: `기술은 도구이고, 사람은 주체다.` → `기술은 도구다. 사람이 그 도구를 쥔다.`
- **기계적 병렬 및 괄호 병기 (B-1, C-1, C-2, C-9):**
  - `첫째, ~. 둘째, ~. 셋째, ~.` 또는 `1) ... 2) ... 3) ...` 장식 열거는 산문으로 합친다.
  - 영어 전문용어 괄호 병기(`소버린 AI(Sovereign AI)`)는 일반 독자용 글에서 첫 1회만 허용한다.

### 2.3 리듬·접속사·서법·형식명사 (Categories E–J)

- **문두 접속사 밀집 제거 (H-1):** `또한`, `따라서`, `그러므로`, `즉`, `나아가`, `더불어`, `아울러`가 한 문단에 3회 이상 나오면 절반 이상 지운다.
- **형식명사·정도부사 절제 (F-1, I-2, I-4):** `매우`, `정말`, `대단히`, `극히`는 수치·비교로 대체하거나 지운다. `~할 필요가 있다`를 `~해야 한다`로 일괄 치환하지 말고 주체와 동사를 쓴다.
- **서법 보존 (Modality Guard):**
  - `~할 수 있을 것으로 보인다` → `~로 보인다` (이중 완곡만 축소)
  - `~로 보인다` → `~이다` (**금지** — 추측을 단정으로 바꾸지 말 것)
  - `~해야 한다` → `~한다` (**금지** — 당위를 사실로 바꾸지 말 것)

### 2.4 한국어 AI 어휘 블랙리스트 (Lexicon v1.3 요약)

- **즉시 교체 대상 (문맥상 비유/직역일 때):**
  - `두 축 / 세 축`, `세 가지 렌즈`, `태피스트리`, `항해하다`(추상), `이음매`, `층위`, `지형`(추상), `공명하다`, `진단은 서늘하다`, `경고는 아프다`, `여백·울림·숨결`, `짚다`(짚고 간다), `세 기둥`, `핵심 기둥`

### 2.5 난해한 직역·전문용어 교체표 (`ko-jargon-calque`)

| 피해야 할 표현 | 쉬운 한국어 대체 |
|---|---|
| `고무도장` | `내용을 보지 않고 습관적으로 승인` |
| `SoT`, `단일 진실 원천` | `기준 원본 데이터` |
| `앵커` (문서/참조 맥락) | `항목 번호 표시` |
| `암호학적 잠금` | `해시 검증으로 수정 차단` |
| `세리머니` | `불필요한 절차·문서 작업` |
