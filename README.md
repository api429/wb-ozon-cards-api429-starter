# Wildberries & Ozon Product Cards Starter for API429 (`wb-ozon-cards-api429-starter`)

## Try it offline

Check the product card batch planner with its built-in sample products.

```sh
python3 -B wb_ozon_cards_starter.py --self-check
```

![Excerpt from the offline run](offline-preview.png)

[Open the guide](https://api429.com/blog/wb-ozon-marketplace-cards-api-generation?utm_source=github&utm_medium=readme&utm_campaign=wb-ozon-cards-api429-starter&utm_content=quickstart)

**Генерация карточек товаров, фото в едином стиле и ответов на отзывы для Wildberries и Ozon через API429**
**Zero-dependency Python 3.10+ starter for Wildberries & Ozon SKU copy, Nano Banana 3 product photography, review replies, and exact unit-economics math on API429.**

Self-contained stdlib-only reference pack for marketplace sellers, catalog agencies, and e-commerce developers using the **API429** gateway (`https://gateway.api429.com/v1`):

- **Structured SKU copy (`POST /v1/chat/completions`, `gemini-3.8-flash`):** Strict JSON Schema requests (`temperature=0.2`, `max_tokens=700`) with client-side validation for Wildberries (`title <= 60` chars, `description <= 2000` chars) and Ozon (`title <= 200` chars, `bullets <= 5`) plus a forbidden-superlative filter (`"лучший"`, `"№1"`, `"100% гарантия"`).
- **Consistent-style product slides (`POST /v1/images/generations`, `gemini-nano-banana-3` / `gemini-3.1-flash-image`):** Studio hero, infographic-ready negative space, lifestyle, and close-up slide payload builders returning `b64_json`.
- **Policy-safe review replies (`POST /v1/chat/completions`, `gemini-3.8-flash`):** Rating-aware (1–5 stars) structured seller responses with escalation flags for 1–2 star buyer issues.
- **Exact `Decimal` batch cost estimator:** Deterministic USD math for `N` SKUs × `K` slides across Nano Banana 3 and Nano Banana 2 resolution tiers.

---

## Canonical Guides & API References

- **Генерация карточек товаров WB и Ozon через API:** [https://api429.com/blog/wb-ozon-marketplace-cards-api-generation](https://api429.com/blog/wb-ozon-marketplace-cards-api-generation?utm_source=github&utm_medium=readme&utm_campaign=wb-ozon-cards-api429-starter&utm_content=guide)
- **Фото товаров в едином стиле через API (Consistent Style):** [https://api429.com/blog/product-photo-consistent-style-api](https://api429.com/blog/product-photo-consistent-style-api?utm_source=github&utm_medium=readme&utm_campaign=wb-ozon-cards-api429-starter&utm_content=guide)
- **Анализ отзывов и ответы покупателям WB и Ozon через API:** [https://api429.com/blog/wb-ozon-reviews-analysis-api](https://api429.com/blog/wb-ozon-reviews-analysis-api?utm_source=github&utm_medium=readme&utm_campaign=wb-ozon-cards-api429-starter&utm_content=guide)
- **Nano Banana API (Nano Banana 3 & Nano Banana 2):** [https://api429.com/nano-banana-api](https://api429.com/nano-banana-api?utm_source=github&utm_medium=readme&utm_campaign=wb-ozon-cards-api429-starter&utm_content=guide)
- **Image Generation API Hub:** [https://api429.com/image-api](https://api429.com/image-api?utm_source=github&utm_medium=readme&utm_campaign=wb-ozon-cards-api429-starter&utm_content=guide)
- **Live Model Catalog:** [https://api429.com/models](https://api429.com/models?utm_source=github&utm_medium=readme&utm_campaign=wb-ozon-cards-api429-starter&utm_content=guide)
- **Pricing Overview:** [https://api429.com/pricing](https://api429.com/pricing?utm_source=github&utm_medium=readme&utm_campaign=wb-ozon-cards-api429-starter&utm_content=guide)

---

## Verified API429 Rate Table

### Text & Structured JSON (`POST https://gateway.api429.com/v1/chat/completions`)

| Model ID | Use Case | Input Rate | Output Rate | Billing Unit |
|---|---|---|---|---|
| `gemini-3.8-flash` | WB/Ozon SKU copy, review replies | **$0.225** | **$1.125** | per 1M tokens |

### Product Photos & Slides (`POST https://gateway.api429.com/v1/images/generations`)

| Model ID | Series | `1K` (`1024x1024`) | `2K` (`2048x2048`) | `4K` (`4096x4096`) | `8K` (`8192x8192`) |
|---|---|---|---|---|---|
| `gemini-nano-banana-3` *(default)* | **Nano Banana 3** | **$0.01008** | **$0.01512** | **$0.0339** | **$0.10206** |
| `gemini-3.1-flash-image` | **Nano Banana 2** | **$0.0201** | **$0.0303** | **$0.0453** | — |

> **Условия оплаты и тест / Payment & Test Balance:** Оплата картой российского банка в личном кабинете, счёт для юрлиц с закрывающими документами, пополнение в USDT и TON, а также **приветственный бонус $10**: $3 за подтверждение Discord в личном кабинете или подписку на Telegram-канал и $7 после пополнения от $5. Бот: [@api429bonus_bot](https://t.me/api429bonus_bot).
> Russian bank card in the client dashboard, B2B bank transfer invoice with closing accounting documents, USDT and TON top-ups, and a **$10 welcome credit**: $3 for confirming your Discord account in the dashboard or subscribing to our Telegram channel and $7 after a top-up of $5 or more. Bot: [@api429bonus_bot](https://t.me/api429bonus_bot).

---

## 100-SKU × 3-Slide Batch Economics Example

Assuming **100 SKUs**, each generating **1 structured card copy** (`800` input tokens + `500` output tokens on `gemini-3.8-flash` = `$0.07425` total text cost) plus **3 consistent product slides** (`300` images total):

| Image Model & Tier | Text (`gemini-3.8-flash`) | Images (300 slides) | Total Batch Cost (100 SKUs) | Cost per SKU |
|---|---|---|---|---|
| `gemini-nano-banana-3` (`1K`) | `$0.07425` | `$3.02400` | **$3.09825** | **$0.03098** |
| `gemini-nano-banana-3` (`2K`) | `$0.07425` | `$4.53600` | **$4.61025** | **$0.04610** |
| `gemini-nano-banana-3` (`4K`) | `$0.07425` | `$10.17000` | **$10.24425** | **$0.10244** |
| `gemini-3.1-flash-image` (`1K`) | `$0.07425` | `$6.03000` | **$6.10425** | **$0.06104** |
| `gemini-3.1-flash-image` (`2K`) | `$0.07425` | `$9.09000` | **$9.16425** | **$0.09164** |
| `gemini-3.1-flash-image` (`4K`) | `$0.07425` | `$13.59000` | **$13.66425** | **$0.13664** |

---

## Quick Start (Zero Dependencies, Offline-First)

Requires **Python 3.10+** (standard library only; no `pip install` needed).

### 1. Run Offline Self-Check (`0` Network Calls)

```bash
python3 -B wb_ozon_cards_starter.py
# or explicitly:
python3 -B wb_ozon_cards_starter.py --self-check
```

Verifies WB/Ozon field-limit validation, forbidden superlative rejection, Nano Banana 3 & 2 image payload builders, 1–5 star review reply guardrails, and exact `Decimal` batch cost calculations offline.

### 2. Print Ready-to-Send JSON Payloads (`--dry-run`)

**Wildberries (`wb`) + Nano Banana 3 (`1K`, default):**

```bash
python3 -B wb_ozon_cards_starter.py \
  --dry-run \
  --marketplace wb \
  --sku "Термокружка 450 мл"
```

**Ozon (`ozon`) + Nano Banana 3 (`2K`):**

```bash
python3 -B wb_ozon_cards_starter.py \
  --dry-run \
  --marketplace ozon \
  --sku "Термокружка вакуумная 450 мл для автомобиля" \
  --image-model gemini-nano-banana-3 \
  --resolution 2K \
  --slides 3
```

### 3. Use as a Python Module in Your Catalog Pipeline

```python
from wb_ozon_cards_starter import (
    build_card_copy_request,
    build_image_request,
    build_review_reply_request,
    estimate_batch_cost,
    validate_card_output,
)

# 1. Build structured card request for Wildberries
copy_req = build_card_copy_request(
    sku_name="Термокружка 450 мл",
    marketplace="wb",
    specs={"Объем": "450 мл", "Материал": "Сталь AISI 304"},
)

# 2. Validate model JSON output on the client side before uploading to WB/Ozon
validated = validate_card_output(
    {
        "title": "Термокружка 450 мл из стали AISI 304",
        "description": "Вакуумная термокружка с двойными стенками и герметичной крышкой.",
        "bullets": ["Объем 450 мл", "Корпус из нержавеющей стали AISI 304"],
        "attributes": {"Объем": "450 мл"},
    },
    marketplace="wb",
)

# 3. Build consistent studio photo request on Nano Banana 3
hero_req = build_image_request(
    sku_name="Термокружка 450 мл",
    slide_role="hero",
    model="gemini-nano-banana-3",
    resolution="1K",
)

# 4. Build policy-safe review reply payload
reply_req = build_review_reply_request(
    review_text="Крышка закрывается плотно, не протекает в рюкзаке.",
    rating=5,
    marketplace="wb",
)

# 5. Estimate 100-SKU batch cost
cost = estimate_batch_cost(skus=100, slides_per_sku=3, image_model="gemini-nano-banana-3", resolution="1K")
print(cost["total_cost_usd"])  # "3.09825"
```

> **Application Responsibility:** Field-limit enforcement, forbidden-claim checks, escalation routing for low-star reviews, retries, and upload deduplication are implemented in your client application before publishing cards to Wildberries or Ozon. Never hardcode `API429_API_KEY` in source files — load it from an environment variable at runtime.

---

## License

MIT License — see [LICENSE](./LICENSE).
