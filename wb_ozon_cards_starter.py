#!/usr/bin/env python3
"""Zero-dependency Python 3.10+ starter for Wildberries & Ozon product cards on API429.

Builds and validates request payloads for:
1. Structured SKU copy generation via POST https://gateway.api429.com/v1/chat/completions
   (default: gemini-3.8-flash, $0.225 input / $1.125 output per 1M tokens).
2. Consistent-style product photo and infographic slide generation via
   POST https://gateway.api429.com/v1/images/generations
   (default: gemini-nano-banana-3; also supports gemini-3.1-flash-image).
3. Policy-safe buyer review reply payloads for 1-5 star ratings.
4. Exact Decimal batch unit-economics estimation for N SKUs x K slides.

Default execution (no arguments or --self-check) runs an offline synthetic self-check
making 0 network calls and prints valid JSON to stdout.
"""
from __future__ import annotations

import argparse
from decimal import Decimal, ROUND_HALF_UP
import json
import re
import sys
from typing import Any

GATEWAY_BASE_URL = "https://gateway.api429.com/v1"
CHAT_COMPLETIONS_URL = f"{GATEWAY_BASE_URL}/chat/completions"
IMAGES_GENERATIONS_URL = f"{GATEWAY_BASE_URL}/images/generations"

DEFAULT_TEXT_MODEL = "gemini-3.8-flash"
DEFAULT_IMAGE_MODEL = "gemini-nano-banana-3"

GEMINI_3_8_FLASH_INPUT_PER_1M_USD = Decimal("0.225")
GEMINI_3_8_FLASH_OUTPUT_PER_1M_USD = Decimal("1.125")

IMAGE_RATES_USD: dict[str, dict[str, Decimal]] = {
    "gemini-nano-banana-3": {
        "1K": Decimal("0.01008"),
        "2K": Decimal("0.01512"),
        "4K": Decimal("0.0339"),
        "8K": Decimal("0.10206"),
    },
    "gemini-3.1-flash-image": {
        "1K": Decimal("0.0201"),
        "2K": Decimal("0.0303"),
        "4K": Decimal("0.0453"),
    },
}

RESOLUTION_TO_SIZE: dict[str, str] = {
    "1K": "1024x1024",
    "2K": "2048x2048",
    "4K": "4096x4096",
    "8K": "8192x8192",
}

SIZE_TO_RESOLUTION: dict[str, str] = {v: k for k, v in RESOLUTION_TO_SIZE.items()}

MARKETPLACE_RULES: dict[str, dict[str, Any]] = {
    "wb": {
        "display_name": "Wildberries",
        "title_max_chars": 60,
        "description_max_chars": 2000,
        "bullets_max_count": 5,
        "bullet_max_chars": 160,
    },
    "ozon": {
        "display_name": "Ozon",
        "title_max_chars": 200,
        "description_max_chars": 4000,
        "bullets_max_count": 5,
        "bullet_max_chars": 200,
    },
}

FORBIDDEN_SUPERLATIVES: tuple[str, ...] = (
    "лучший",
    "лучшая",
    "лучшее",
    "лучшие",
    "№1",
    "#1",
    "номер 1",
    "100% гарантия",
    "гарантия 100%",
    "аналогов нет",
    "хит продаж",
)

SLIDE_ROLE_PROMPTS: dict[str, str] = {
    "hero": (
        "Hero cover product photograph, centered subject occupying 70% of frame, "
        "clean light-neutral matte studio backdrop, soft diffused key light, subtle natural shadow, "
        "generous upper and side margins for marketplace badges, zero overlaid text or watermarks."
    ),
    "infographic_specs": (
        "Studio product composition aligned to the right half of the frame with clean uncluttered "
        "negative space on the left for post-production Russian infographic callouts, identical lighting "
        "temperature and backdrop tone as hero shot, zero baked-in letters or garbled labels."
    ),
    "lifestyle": (
        "Editorial in-use lifestyle product photograph matching the brand color palette and natural "
        "daylight tone, realistic everyday setting, crisp focus on the product, no text overlays."
    ),
    "closeup_detail": (
        "Macro detail product photograph highlighting material finish, stitching, lid seal, or surface "
        "texture under consistent neutral studio lighting, shallow depth of field, zero text."
    ),
}

DEFAULT_DRY_RUN_SLIDES: tuple[str, ...] = ("hero", "infographic_specs", "lifestyle")
USD_QUANT = Decimal("0.00001")


def _require_non_empty_str(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string.")
    return value.strip()


def _require_marketplace(marketplace: str) -> tuple[str, dict[str, Any]]:
    if not isinstance(marketplace, str):
        raise ValueError("marketplace must be a string ('wb' or 'ozon').")
    mp = marketplace.strip().lower()
    if mp not in MARKETPLACE_RULES:
        supported = ", ".join(sorted(MARKETPLACE_RULES))
        raise ValueError(f"Unsupported marketplace {marketplace!r}. Supported: {supported}.")
    return mp, MARKETPLACE_RULES[mp]


def _normalize_for_superlative_check(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def _find_forbidden_superlatives(text: str) -> list[str]:
    normalized = _normalize_for_superlative_check(text)
    found: list[str] = []
    for phrase in FORBIDDEN_SUPERLATIVES:
        if phrase in normalized:
            found.append(phrase)
    return found


def build_card_copy_request(
    sku_name: str,
    marketplace: str = "wb",
    *,
    category: str = "",
    specs: dict[str, str] | None = None,
    keywords: list[str] | None = None,
    model: str = DEFAULT_TEXT_MODEL,
) -> dict[str, Any]:
    """Build a strict JSON-schema /v1/chat/completions payload for WB or Ozon SKU copy."""
    sku_clean = _require_non_empty_str(sku_name, "sku_name")
    mp, rules = _require_marketplace(marketplace)
    model_clean = _require_non_empty_str(model, "model")

    clean_specs: dict[str, str] = {}
    if specs is not None:
        if not isinstance(specs, dict):
            raise ValueError("specs must be a dictionary of attribute names to string values.")
        for key, val in specs.items():
            clean_specs[_require_non_empty_str(key, "specs key")] = _require_non_empty_str(
                val, f"specs[{key!r}]"
            )

    clean_keywords: list[str] = []
    if keywords is not None:
        if not isinstance(keywords, list):
            raise ValueError("keywords must be a list of strings.")
        clean_keywords = [_require_non_empty_str(item, "keyword") for item in keywords]

    schema: dict[str, Any] = {
        "type": "object",
        "additionalProperties": False,
        "required": ["title", "description", "bullets", "attributes"],
        "properties": {
            "title": {
                "type": "string",
                "maxLength": rules["title_max_chars"],
                "description": (
                    f"{rules['display_name']} product title, strictly <= {rules['title_max_chars']} characters."
                ),
            },
            "description": {
                "type": "string",
                "maxLength": rules["description_max_chars"],
                "description": (
                    f"{rules['display_name']} factual description, strictly <= {rules['description_max_chars']} characters."
                ),
            },
            "bullets": {
                "type": "array",
                "minItems": 1,
                "maxItems": rules["bullets_max_count"],
                "items": {
                    "type": "string",
                    "maxLength": rules["bullet_max_chars"],
                },
                "description": f"At most {rules['bullets_max_count']} factual bullet points.",
            },
            "attributes": {
                "type": "object",
                "additionalProperties": {"type": "string"},
                "description": "Normalized key-value specifications grounded in supplied facts.",
            },
        },
    }

    system_prompt = (
        f"You are an e-commerce catalog copywriter for {rules['display_name']}. "
        "Return strict JSON matching the provided schema in Russian. "
        f"Hard limits: title <= {rules['title_max_chars']} characters, "
        f"description <= {rules['description_max_chars']} characters, "
        f"bullets <= {rules['bullets_max_count']} items (each <= {rules['bullet_max_chars']} characters). "
        "Use only factual product characteristics provided in the input; never invent specifications, "
        "certifications, or warranty periods. "
        "Never use forbidden marketing superlatives such as 'лучший', '№1', '100% гарантия', or 'аналогов нет'."
    )

    user_payload: dict[str, Any] = {
        "marketplace": mp,
        "sku_name": sku_clean,
        "category": category.strip() if isinstance(category, str) else "",
        "specs": clean_specs,
        "target_keywords": clean_keywords,
    }

    return {
        "method": "POST",
        "url": CHAT_COMPLETIONS_URL,
        "marketplace": mp,
        "limits": dict(rules),
        "body": {
            "model": model_clean,
            "temperature": 0.2,
            "max_tokens": 700,
            "stream": False,
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": f"{mp}_sku_card",
                    "strict": True,
                    "schema": schema,
                },
            },
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False)},
            ],
        },
    }


def validate_card_output(payload: dict[str, Any] | str, marketplace: str) -> dict[str, Any]:
    """Validate generated WB or Ozon SKU card JSON against length and policy rules."""
    mp, rules = _require_marketplace(marketplace)

    if isinstance(payload, str):
        try:
            data = json.loads(payload)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Card payload is not valid JSON: {exc}") from exc
    else:
        data = payload

    if not isinstance(data, dict):
        raise ValueError("Card payload must be a JSON object.")

    errors: list[str] = []

    title = data.get("title")
    if not isinstance(title, str) or not title.strip():
        errors.append("title must be a non-empty string.")
        title_clean = ""
    else:
        title_clean = title.strip()
        if len(title_clean) > rules["title_max_chars"]:
            errors.append(
                f"{rules['display_name']} title exceeds {rules['title_max_chars']} chars "
                f"(got {len(title_clean)})."
            )
        for bad in _find_forbidden_superlatives(title_clean):
            errors.append(f"Forbidden marketing superlative in title: {bad!r}.")

    description = data.get("description")
    if not isinstance(description, str) or not description.strip():
        errors.append("description must be a non-empty string.")
        description_clean = ""
    else:
        description_clean = description.strip()
        if len(description_clean) > rules["description_max_chars"]:
            errors.append(
                f"{rules['display_name']} description exceeds {rules['description_max_chars']} chars "
                f"(got {len(description_clean)})."
            )
        for bad in _find_forbidden_superlatives(description_clean):
            errors.append(f"Forbidden marketing superlative in description: {bad!r}.")

    bullets = data.get("bullets")
    bullets_clean: list[str] = []
    if not isinstance(bullets, list) or not bullets:
        errors.append("bullets must be a non-empty list of strings.")
    else:
        if len(bullets) > rules["bullets_max_count"]:
            errors.append(
                f"{rules['display_name']} bullets exceed {rules['bullets_max_count']} items "
                f"(got {len(bullets)})."
            )
        for idx, bullet in enumerate(bullets):
            if not isinstance(bullet, str) or not bullet.strip():
                errors.append(f"bullets[{idx}] must be a non-empty string.")
                continue
            item = bullet.strip()
            if len(item) > rules["bullet_max_chars"]:
                errors.append(
                    f"bullets[{idx}] exceeds {rules['bullet_max_chars']} chars (got {len(item)})."
                )
            for bad in _find_forbidden_superlatives(item):
                errors.append(f"Forbidden marketing superlative in bullets[{idx}]: {bad!r}.")
            bullets_clean.append(item)

    attributes = data.get("attributes", {})
    attributes_clean: dict[str, str] = {}
    if not isinstance(attributes, dict):
        errors.append("attributes must be a JSON object of string values.")
    else:
        for key, val in attributes.items():
            if not isinstance(key, str) or not key.strip() or not isinstance(val, str) or not val.strip():
                errors.append(f"attributes[{key!r}] must have non-empty string key and value.")
                continue
            val_clean = val.strip()
            for bad in _find_forbidden_superlatives(val_clean):
                errors.append(f"Forbidden marketing superlative in attributes[{key!r}]: {bad!r}.")
            attributes_clean[key.strip()] = val_clean

    if errors:
        raise ValueError("; ".join(errors))

    return {
        "ok": True,
        "marketplace": mp,
        "title_chars": len(title_clean),
        "description_chars": len(description_clean),
        "bullets_count": len(bullets_clean),
        "card": {
            "title": title_clean,
            "description": description_clean,
            "bullets": bullets_clean,
            "attributes": attributes_clean,
        },
    }


def _resolve_image_model_and_size(
    model: str,
    resolution: str | None,
    size: str | None,
) -> tuple[str, str, str, Decimal]:
    if not isinstance(model, str) or model.strip() not in IMAGE_RATES_USD:
        supported_models = ", ".join(sorted(IMAGE_RATES_USD))
        raise ValueError(f"Unsupported image model {model!r}. Supported: {supported_models}.")
    model_clean = model.strip()
    supported_tiers = IMAGE_RATES_USD[model_clean]

    tier_from_res: str | None = None
    if resolution is not None:
        if not isinstance(resolution, str):
            raise ValueError("resolution must be a string tier such as '1K', '2K', '4K', or '8K'.")
        tier_from_res = resolution.strip().upper()
        if tier_from_res not in supported_tiers:
            allowed = ", ".join(supported_tiers)
            raise ValueError(
                f"Resolution {resolution!r} is not supported for {model_clean}. Supported: {allowed}."
            )

    tier_from_size: str | None = None
    size_clean: str | None = None
    if size is not None:
        if not isinstance(size, str) or size.strip() not in SIZE_TO_RESOLUTION:
            allowed_sizes = ", ".join(RESOLUTION_TO_SIZE[t] for t in supported_tiers)
            raise ValueError(
                f"Invalid image size {size!r} for {model_clean}. Supported: {allowed_sizes}."
            )
        size_clean = size.strip()
        tier_from_size = SIZE_TO_RESOLUTION[size_clean]
        if tier_from_size not in supported_tiers:
            allowed_sizes = ", ".join(RESOLUTION_TO_SIZE[t] for t in supported_tiers)
            raise ValueError(
                f"Image size {size_clean!r} ({tier_from_size}) is not supported for {model_clean}. "
                f"Supported: {allowed_sizes}."
            )

    if tier_from_res is not None and tier_from_size is not None and tier_from_res != tier_from_size:
        raise ValueError(
            f"Conflicting resolution {tier_from_res!r} and size {size_clean!r} "
            f"(expected {RESOLUTION_TO_SIZE[tier_from_res]!r})."
        )

    final_tier = tier_from_res or tier_from_size or "1K"
    final_size = size_clean or RESOLUTION_TO_SIZE[final_tier]
    return model_clean, final_tier, final_size, supported_tiers[final_tier]


def build_image_request(
    sku_name: str,
    slide_role: str = "hero",
    *,
    model: str = DEFAULT_IMAGE_MODEL,
    resolution: str | None = None,
    size: str | None = None,
    style_anchor: str = "warm minimalist studio, 5500K diffused softbox, soft light-gray cyclorama #F3F4F6",
    brand_palette: str = "matte graphite, warm cream, brushed stainless steel",
) -> dict[str, Any]:
    """Build a consistent-style /v1/images/generations request for Nano Banana 3 or 2."""
    sku_clean = _require_non_empty_str(sku_name, "sku_name")
    role_clean = _require_non_empty_str(slide_role, "slide_role")
    style_clean = _require_non_empty_str(style_anchor, "style_anchor")
    palette_clean = _require_non_empty_str(brand_palette, "brand_palette")

    model_clean, final_tier, final_size, unit_usd = _resolve_image_model_and_size(
        model=model,
        resolution=resolution,
        size=size,
    )

    role_direction = SLIDE_ROLE_PROMPTS.get(
        role_clean,
        f"Commercial marketplace slide focusing on {role_clean}, crisp focus, zero text overlays.",
    )
    prompt = (
        f"Commercial e-commerce product photography for SKU: {sku_clean}. "
        f"Slide role: {role_clean}. {role_direction} "
        f"Consistent catalog style lock: {style_clean}. "
        f"Brand color palette: {palette_clean}. "
        "Keep exact product proportions and surface finish consistent across every slide in the set."
    )

    return {
        "method": "POST",
        "url": IMAGES_GENERATIONS_URL,
        "sku_name": sku_clean,
        "slide_role": role_clean,
        "resolution": final_tier,
        "estimated_unit_usd": str(unit_usd),
        "body": {
            "model": model_clean,
            "prompt": prompt,
            "n": 1,
            "size": final_size,
            "response_format": "b64_json",
        },
    }


def build_review_reply_request(
    review_text: str,
    rating: int,
    marketplace: str = "wb",
    *,
    sku_name: str = "",
    model: str = DEFAULT_TEXT_MODEL,
) -> dict[str, Any]:
    """Build a policy-safe /v1/chat/completions payload for a 1-5 star marketplace review reply."""
    review_clean = _require_non_empty_str(review_text, "review_text")
    if isinstance(rating, bool) or not isinstance(rating, int) or not (1 <= rating <= 5):
        raise ValueError("rating must be an integer between 1 and 5.")
    mp, rules = _require_marketplace(marketplace)
    model_clean = _require_non_empty_str(model, "model")

    if rating <= 2:
        tone_guidance = (
            "Respond politely and empathetically in Russian, acknowledge the issue without arguing, "
            "and direct the buyer to the official marketplace return/support chat. "
            "Set requires_escalation=true."
        )
    elif rating == 3:
        tone_guidance = (
            "Thank the buyer for balanced feedback in Russian, briefly clarify care/usage guidance "
            "grounded in facts, and note that feedback is forwarded to quality control."
        )
    else:
        tone_guidance = (
            "Thank the buyer warmly and concisely in Russian without promotional spam or superlatives."
        )

    schema: dict[str, Any] = {
        "type": "object",
        "additionalProperties": False,
        "required": ["reply_text", "sentiment", "requires_escalation"],
        "properties": {
            "reply_text": {
                "type": "string",
                "maxLength": 500,
                "description": "Concise marketplace-compliant seller response in Russian.",
            },
            "sentiment": {
                "type": "string",
                "enum": ["negative", "neutral", "positive"],
            },
            "requires_escalation": {
                "type": "boolean",
            },
        },
    }

    system_prompt = (
        f"You draft customer-service review replies for a {rules['display_name']} seller. "
        f"{tone_guidance} "
        "Never include external URLs, phone numbers, messengers, personal data, or unverified promises. "
        "Return strict JSON matching the schema."
    )

    user_payload = {
        "marketplace": mp,
        "sku_name": sku_name.strip() if isinstance(sku_name, str) else "",
        "rating": rating,
        "review_text": review_clean,
    }

    return {
        "method": "POST",
        "url": CHAT_COMPLETIONS_URL,
        "marketplace": mp,
        "rating": rating,
        "escalation_recommended": rating <= 2,
        "body": {
            "model": model_clean,
            "temperature": 0.2,
            "max_tokens": 350,
            "stream": False,
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": f"{mp}_review_reply",
                    "strict": True,
                    "schema": schema,
                },
            },
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False)},
            ],
        },
    }


def _require_non_negative_int(value: Any, field_name: str, *, minimum: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ValueError(f"{field_name} must be an integer >= {minimum}.")
    return value


def estimate_batch_cost(
    skus: int,
    slides_per_sku: int = 3,
    *,
    image_model: str = DEFAULT_IMAGE_MODEL,
    resolution: str = "1K",
    input_tokens_per_sku: int = 800,
    output_tokens_per_sku: int = 500,
    reviews_per_sku: int = 0,
    review_input_tokens: int = 350,
    review_output_tokens: int = 150,
) -> dict[str, Any]:
    """Compute exact Decimal USD cost for N SKUs x K slides + optional review replies."""
    skus_int = _require_non_negative_int(skus, "skus", minimum=1)
    slides_int = _require_non_negative_int(slides_per_sku, "slides_per_sku", minimum=0)
    in_tok = _require_non_negative_int(input_tokens_per_sku, "input_tokens_per_sku", minimum=0)
    out_tok = _require_non_negative_int(output_tokens_per_sku, "output_tokens_per_sku", minimum=0)
    rev_count = _require_non_negative_int(reviews_per_sku, "reviews_per_sku", minimum=0)
    rev_in = _require_non_negative_int(review_input_tokens, "review_input_tokens", minimum=0)
    rev_out = _require_non_negative_int(review_output_tokens, "review_output_tokens", minimum=0)

    model_clean, tier_clean, _, unit_image_usd = _resolve_image_model_and_size(
        model=image_model,
        resolution=resolution,
        size=None,
    )

    million = Decimal("1000000")
    total_input_tokens = skus_int * (in_tok + rev_count * rev_in)
    total_output_tokens = skus_int * (out_tok + rev_count * rev_out)
    total_images = skus_int * slides_int

    text_usd = (
        Decimal(total_input_tokens) * GEMINI_3_8_FLASH_INPUT_PER_1M_USD / million
        + Decimal(total_output_tokens) * GEMINI_3_8_FLASH_OUTPUT_PER_1M_USD / million
    )
    images_usd = Decimal(total_images) * unit_image_usd
    total_usd = text_usd + images_usd
    per_sku_usd = total_usd / Decimal(skus_int)

    return {
        "skus": skus_int,
        "slides_per_sku": slides_int,
        "total_images": total_images,
        "text_model": DEFAULT_TEXT_MODEL,
        "image_model": model_clean,
        "resolution": tier_clean,
        "image_unit_usd": str(unit_image_usd),
        "total_input_tokens": total_input_tokens,
        "total_output_tokens": total_output_tokens,
        "text_cost_usd": f"{text_usd.quantize(USD_QUANT, rounding=ROUND_HALF_UP):.5f}",
        "images_cost_usd": f"{images_usd.quantize(USD_QUANT, rounding=ROUND_HALF_UP):.5f}",
        "total_cost_usd": f"{total_usd.quantize(USD_QUANT, rounding=ROUND_HALF_UP):.5f}",
        "per_sku_cost_usd": f"{per_sku_usd.quantize(USD_QUANT, rounding=ROUND_HALF_UP):.5f}",
    }


def run_dry_run(
    sku_name: str,
    marketplace: str = "wb",
    *,
    image_model: str = DEFAULT_IMAGE_MODEL,
    resolution: str = "1K",
    slides: int = 3,
    category: str = "",
    review_text: str | None = None,
    rating: int = 5,
) -> dict[str, Any]:
    """Build ready-to-send WB/Ozon JSON payloads offline (0 network calls)."""
    slides_int = _require_non_negative_int(slides, "slides", minimum=0)
    card_req = build_card_copy_request(
        sku_name=sku_name,
        marketplace=marketplace,
        category=category,
    )
    roles = list(DEFAULT_DRY_RUN_SLIDES)
    if slides_int > len(roles):
        roles.extend(f"detail_slide_{i}" for i in range(len(roles) + 1, slides_int + 1))
    image_reqs = [
        build_image_request(
            sku_name=sku_name,
            slide_role=role,
            model=image_model,
            resolution=resolution,
        )
        for role in roles[:slides_int]
    ]
    sample_review = review_text or "Хорошее качество сборки, держит тепло около 6 часов, удобно лежит в руке."
    review_req = build_review_reply_request(
        review_text=sample_review,
        rating=rating,
        marketplace=marketplace,
        sku_name=sku_name,
    )
    estimate = estimate_batch_cost(
        skus=1,
        slides_per_sku=slides_int,
        image_model=image_model,
        resolution=resolution,
        reviews_per_sku=1,
    )
    return {
        "mode": "dry_run",
        "network_calls": 0,
        "marketplace": card_req["marketplace"],
        "sku": sku_name.strip(),
        "card_copy_request": card_req,
        "image_requests": image_reqs,
        "review_reply_request": review_req,
        "single_sku_estimate": estimate,
    }


def run_self_check() -> dict[str, Any]:
    """Execute deterministic offline self-checks with 0 network calls."""
    wb_req = build_card_copy_request(
        sku_name="Термокружка вакуумная 450 мл нержавеющая сталь",
        marketplace="wb",
        category="Посуда и термосы",
        specs={"Объем": "450 мл", "Материал": "Сталь AISI 304", "Крышка": "С кнопкой-клапаном"},
        keywords=["термокружка 450 мл", "кружка термос в машину"],
    )
    assert wb_req["url"] == CHAT_COMPLETIONS_URL
    assert wb_req["body"]["model"] == DEFAULT_TEXT_MODEL
    assert wb_req["body"]["temperature"] == 0.2
    assert wb_req["body"]["max_tokens"] == 700

    clean_wb_card = {
        "title": "Термокружка 450 мл из стали AISI 304 с клапаном",
        "description": (
            "Вакуумная термокружка объемом 450 мл с двойными стенками из нержавеющей стали AISI 304. "
            "Подходит для стандартного автомобильного подстаканника и ежедневных поездок."
        ),
        "bullets": [
            "Объем 450 мл и корпус из стали AISI 304",
            "Герметичная крышка с кнопкой-клапаном",
            "Силиконовое дно для устойчивости на столе",
        ],
        "attributes": {"Объем": "450 мл", "Материал": "Нержавеющая сталь AISI 304"},
    }
    validated_wb = validate_card_output(clean_wb_card, "wb")
    assert validated_wb["ok"] is True

    # Confirm WB >60 char title rejection
    overflow_rejected = False
    try:
        validate_card_output({**clean_wb_card, "title": "А" * 61}, "wb")
    except ValueError:
        overflow_rejected = True
    assert overflow_rejected

    # Confirm banned superlative rejection
    superlative_rejected = False
    try:
        validate_card_output({**clean_wb_card, "title": "Лучший термос №1 100% гарантия"}, "wb")
    except ValueError:
        superlative_rejected = True
    assert superlative_rejected

    # Confirm Ozon valid card and >5 bullets rejection
    ozon_req = build_card_copy_request(
        sku_name="Термокружка 450 мл для автомобиля с герметичной крышкой",
        marketplace="ozon",
    )
    assert ozon_req["limits"]["title_max_chars"] == 200
    validated_ozon = validate_card_output(clean_wb_card, "ozon")
    assert validated_ozon["ok"] is True

    ozon_bullets_rejected = False
    try:
        validate_card_output({**clean_wb_card, "bullets": ["Пункт"] * 6}, "ozon")
    except ValueError:
        ozon_bullets_rejected = True
    assert ozon_bullets_rejected

    # Confirm Nano Banana 3 (default) and Nano Banana 2 image payload builders
    nb3_req = build_image_request("Термокружка 450 мл", slide_role="hero")
    assert nb3_req["url"] == IMAGES_GENERATIONS_URL
    assert nb3_req["body"]["model"] == "gemini-nano-banana-3"
    assert nb3_req["body"]["size"] == "1024x1024"
    assert nb3_req["body"]["response_format"] == "b64_json"

    nb2_req = build_image_request(
        "Термокружка 450 мл",
        slide_role="lifestyle",
        model="gemini-3.1-flash-image",
        resolution="2K",
    )
    assert nb2_req["body"]["model"] == "gemini-3.1-flash-image"
    assert nb2_req["body"]["size"] == "2048x2048"

    invalid_tier_rejected = False
    try:
        build_image_request("Термокружка 450 мл", model="gemini-3.1-flash-image", resolution="8K")
    except ValueError:
        invalid_tier_rejected = True
    assert invalid_tier_rejected

    # Confirm review reply payload builder
    review_req = build_review_reply_request(
        review_text="Крышка пришла с небольшой царапиной, расстроился.",
        rating=2,
        marketplace="wb",
        sku_name="Термокружка 450 мл",
    )
    assert review_req["escalation_recommended"] is True

    # Confirm exact Decimal batch cost math for 100 SKUs x 3 slides
    batch_nb3_1k = estimate_batch_cost(100, 3, image_model="gemini-nano-banana-3", resolution="1K")
    batch_nb2_1k = estimate_batch_cost(100, 3, image_model="gemini-3.1-flash-image", resolution="1K")
    assert batch_nb3_1k["total_cost_usd"] == "3.09825"
    assert batch_nb2_1k["total_cost_usd"] == "6.10425"

    return {
        "ok": True,
        "default_text_model": DEFAULT_TEXT_MODEL,
        "default_image_model": DEFAULT_IMAGE_MODEL,
        "batch_100_skus_3_slides_nb3_1k_usd": batch_nb3_1k["total_cost_usd"],
        "batch_100_skus_3_slides_nb2_1k_usd": batch_nb2_1k["total_cost_usd"],
        "rates_verified": {
            "gemini_3_8_flash_input_per_1m_usd": str(GEMINI_3_8_FLASH_INPUT_PER_1M_USD),
            "gemini_3_8_flash_output_per_1m_usd": str(GEMINI_3_8_FLASH_OUTPUT_PER_1M_USD),
            "gemini_nano_banana_3_1k_usd": str(IMAGE_RATES_USD["gemini-nano-banana-3"]["1K"]),
            "gemini_nano_banana_3_2k_usd": str(IMAGE_RATES_USD["gemini-nano-banana-3"]["2K"]),
            "gemini_nano_banana_3_4k_usd": str(IMAGE_RATES_USD["gemini-nano-banana-3"]["4K"]),
            "gemini_nano_banana_3_8k_usd": str(IMAGE_RATES_USD["gemini-nano-banana-3"]["8K"]),
            "gemini_3_1_flash_image_1k_usd": str(IMAGE_RATES_USD["gemini-3.1-flash-image"]["1K"]),
            "gemini_3_1_flash_image_2k_usd": str(IMAGE_RATES_USD["gemini-3.1-flash-image"]["2K"]),
            "gemini_3_1_flash_image_4k_usd": str(IMAGE_RATES_USD["gemini-3.1-flash-image"]["4K"]),
        },
        "checks_passed": {
            "wb_card_limits_and_superlatives": True,
            "ozon_card_limits_and_bullets": True,
            "nano_banana_3_and_2_image_payloads": True,
            "review_reply_guardrails": True,
            "batch_cost_math": True,
        },
        "network_calls": 0,
    }


def _build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Offline-first Wildberries & Ozon SKU card, Nano Banana 3 image, and review reply "
            "payload builder for API429."
        )
    )
    parser.add_argument(
        "--self-check",
        action="store_true",
        help="Run the offline synthetic self-check (default when no flags are provided).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print ready-to-send JSON payloads for a single SKU without making network calls.",
    )
    parser.add_argument(
        "--marketplace",
        choices=("wb", "ozon"),
        default="wb",
        help="Target marketplace for --dry-run (default: wb).",
    )
    parser.add_argument(
        "--sku",
        default="Термокружка 450 мл",
        help="Product SKU title for --dry-run.",
    )
    parser.add_argument(
        "--category",
        default="",
        help="Optional marketplace category for --dry-run.",
    )
    parser.add_argument(
        "--image-model",
        choices=tuple(IMAGE_RATES_USD.keys()),
        default=DEFAULT_IMAGE_MODEL,
        help=f"Image generation model for --dry-run (default: {DEFAULT_IMAGE_MODEL}).",
    )
    parser.add_argument(
        "--resolution",
        default="1K",
        help="Image resolution tier (1K, 2K, 4K, or 8K for gemini-nano-banana-3).",
    )
    parser.add_argument(
        "--slides",
        type=int,
        default=3,
        help="Number of product slides to generate in --dry-run (default: 3).",
    )
    parser.add_argument(
        "--review",
        default=None,
        help="Optional buyer review text for --dry-run.",
    )
    parser.add_argument(
        "--rating",
        type=int,
        default=5,
        help="Buyer review star rating (1-5) for --dry-run (default: 5).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_arg_parser()
    args = parser.parse_args(argv)

    if args.dry_run:
        payload = run_dry_run(
            sku_name=args.sku,
            marketplace=args.marketplace,
            image_model=args.image_model,
            resolution=args.resolution,
            slides=args.slides,
            category=args.category,
            review_text=args.review,
            rating=args.rating,
        )
    else:
        payload = run_self_check()

    print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
