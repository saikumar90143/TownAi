import re
from typing import Any
from uuid import UUID

from fastapi import status
from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.modules.catalog.models import (
    AttributeValueType,
    Category,
    CategoryAttribute,
    Tag,
    TagStatus,
)
from app.modules.listings.models import (
    Business,
    BusinessCategory,
    BusinessStatus,
    BusinessTag,
    BusinessTagStatus,
)
from app.modules.moderation.models import AuditLog

TAG_CLEAN_RE = re.compile(r"[^\w\u0C00-\u0C7F\s'-]+")
SPACE_RE = re.compile(r"\s+")
SLUG_RE = re.compile(r"[^a-z0-9]+")

# Simple guard against obvious keyword stuffing / spam tokens
DISALLOWED_TAG_PATTERNS = (
    re.compile(r"(.)\1{4,}"),  # e.g., aaaaa
    re.compile(r"https?://|www\.", re.IGNORECASE),
    re.compile(r"\b(?:free\s+money|guaranteed\s+#1|best\s+in\s+world)\b", re.IGNORECASE),
)


def normalize_tag_key(text: str) -> str:
    cleaned = TAG_CLEAN_RE.sub(" ", text.strip().lower())
    return SPACE_RE.sub(" ", cleaned).strip()


def slugify_tag(text: str) -> str:
    base = SLUG_RE.sub("-", text.strip().lower()).strip("-")[:100]
    return base or "tag"


def validate_tag_phrase(phrase: str) -> str:
    cleaned = SPACE_RE.sub(" ", phrase.strip())
    if len(cleaned) < 2 or len(cleaned) > 60:
        raise AppError(
            code="VALIDATION_ERROR",
            message="Each search keyword must be between 2 and 60 characters.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    words = cleaned.split(" ")
    if len(words) > 6:
        raise AppError(
            code="VALIDATION_ERROR",
            message="Search keywords should be concise phrases (maximum 6 words).",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    if len(words) >= 3 and len(set(w.lower() for w in words)) <= len(words) // 2:
        raise AppError(
            code="VALIDATION_ERROR",
            message="Repeated words / keyword stuffing is not allowed.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    for pattern in DISALLOWED_TAG_PATTERNS:
        if pattern.search(cleaned):
            raise AppError(
                code="VALIDATION_ERROR",
                message=f"Keyword '{cleaned}' is not permitted.",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
    return cleaned


class DiscoverabilityService:
    """Manages category tags, business keywords, and dynamic category attributes."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_approved_tags_for_category(self, category_id: UUID | None) -> list[Tag]:
        stmt = select(Tag).where(
            Tag.status == TagStatus.APPROVED,
            Tag.is_active.is_(True),
        )
        if category_id is not None:
            stmt = stmt.where(or_(Tag.category_id == category_id, Tag.category_id.is_(None)))
        stmt = stmt.order_by(Tag.category_id.is_(None), Tag.name_en.asc()).limit(100)
        return list((await self.session.execute(stmt)).scalars().all())

    async def list_business_tags(self, business_id: UUID) -> list[tuple[BusinessTag, Tag]]:
        rows = (
            await self.session.execute(
                select(BusinessTag, Tag)
                .join(Tag, Tag.id == BusinessTag.tag_id)
                .where(BusinessTag.business_id == business_id)
                .order_by(BusinessTag.created_at.asc())
            )
        ).all()
        return [(row[0], row[1]) for row in rows]

    async def sync_business_tags(
        self,
        *,
        business: Business,
        actor_user_id: UUID,
        tag_ids: list[UUID],
        suggested_keywords: list[dict[str, Any]],
    ) -> list[tuple[BusinessTag, Tag]]:
        """Attach approved tags and create/queue owner-suggested keywords with strict limits."""
        max_tags = get_settings().business_max_tags
        dedup_tag_ids = list(dict.fromkeys(tag_ids))

        # Validate suggested keywords against stuffing and competitor names in the same town
        normalized_suggestions: list[tuple[str, str, str | None, list[str]]] = []
        seen_keys: set[str] = set()
        for item in suggested_keywords:
            raw_en = str(item.get("name_en", "")).strip()
            cleaned_en = validate_tag_phrase(raw_en)
            norm = normalize_tag_key(cleaned_en)
            if not norm or norm in seen_keys:
                continue
            seen_keys.add(norm)
            raw_te = item.get("name_te")
            name_te = (
                str(raw_te).strip()[:120] if isinstance(raw_te, str) and raw_te.strip() else None
            )
            raw_trans = item.get("transliterations") or []
            trans = [str(t).strip()[:80] for t in raw_trans if isinstance(t, str) and t.strip()][:5]
            normalized_suggestions.append((norm, cleaned_en, name_te, trans))

        if len(dedup_tag_ids) + len(normalized_suggestions) > max_tags:
            raise AppError(
                code="VALIDATION_ERROR",
                message=f"A business can have at most {max_tags} search keywords/tags.",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        # Reject competitor business names in the same town
        if seen_keys:
            other_names: list[str] = list(
                (
                    await self.session.execute(
                        select(func.lower(Business.name_en)).where(
                            Business.town_id == business.town_id,
                            Business.id != business.id,
                            Business.status == BusinessStatus.PUBLISHED,
                            Business.deleted_at.is_(None),
                        )
                    )
                )
                .scalars()
                .all()
            )
            other_normalized = {normalize_tag_key(n) for n in other_names if n}
            for norm, cleaned_en, _, _ in normalized_suggestions:
                if norm in other_normalized:
                    raise AppError(
                        code="VALIDATION_ERROR",
                        message=(
                            f"Keyword '{cleaned_en}' matches another business name "
                            "and is not allowed."
                        ),
                        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    )

        # Resolve primary category for newly suggested tags
        primary_cat_id = (
            await self.session.execute(
                select(BusinessCategory.category_id)
                .where(
                    BusinessCategory.business_id == business.id,
                    BusinessCategory.is_primary.is_(True),
                )
                .limit(1)
            )
        ).scalar_one_or_none()

        target_links: dict[UUID, BusinessTagStatus] = {}

        if dedup_tag_ids:
            existing_tags = list(
                (
                    await self.session.execute(
                        select(Tag).where(
                            Tag.id.in_(dedup_tag_ids),
                            Tag.is_active.is_(True),
                            Tag.status != TagStatus.REJECTED,
                            Tag.status != TagStatus.INACTIVE,
                        )
                    )
                )
                .scalars()
                .all()
            )
            if len(existing_tags) != len(dedup_tag_ids):
                raise AppError(
                    code="VALIDATION_ERROR",
                    message="One or more selected tags are invalid or inactive.",
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                )
            for tag in existing_tags:
                target_links[tag.id] = (
                    BusinessTagStatus.APPROVED
                    if tag.status == TagStatus.APPROVED
                    else BusinessTagStatus.PENDING
                )

        auto_approve = business.status == BusinessStatus.PUBLISHED

        for norm, cleaned_en, name_te, trans in normalized_suggestions:
            existing = (
                await self.session.execute(select(Tag).where(Tag.normalized_key == norm))
            ).scalar_one_or_none()
            if existing is not None:
                if (
                    existing.status in (TagStatus.REJECTED, TagStatus.INACTIVE)
                    or not existing.is_active
                ):
                    raise AppError(
                        code="VALIDATION_ERROR",
                        message=f"Keyword '{cleaned_en}' is not allowed.",
                        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    )
                if auto_approve and existing.status == TagStatus.PENDING:
                    existing.status = TagStatus.APPROVED
                    existing.is_active = True
                target_links[existing.id] = (
                    BusinessTagStatus.APPROVED
                    if existing.status == TagStatus.APPROVED
                    else BusinessTagStatus.PENDING
                )
            else:
                base_slug = slugify_tag(cleaned_en)
                slug_exists = (
                    await self.session.execute(select(Tag.id).where(Tag.slug == base_slug))
                ).scalar_one_or_none()
                slug = f"{base_slug}-{str(business.id)[:6]}" if slug_exists else base_slug
                new_tag = Tag(
                    slug=slug,
                    name_en=cleaned_en,
                    name_te=name_te,
                    transliterations=trans,
                    normalized_key=norm,
                    category_id=primary_cat_id,
                    status=TagStatus.APPROVED if auto_approve else TagStatus.PENDING,
                    is_active=True,
                    created_by_user_id=actor_user_id,
                )
                self.session.add(new_tag)
                await self.session.flush()
                target_links[new_tag.id] = (
                    BusinessTagStatus.APPROVED if auto_approve else BusinessTagStatus.PENDING
                )

        if len(target_links) > max_tags:
            raise AppError(
                code="VALIDATION_ERROR",
                message=f"A business can have at most {max_tags} search keywords/tags.",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        await self.session.execute(
            delete(BusinessTag).where(BusinessTag.business_id == business.id)
        )
        for tid, bt_status in target_links.items():
            self.session.add(
                BusinessTag(
                    business_id=business.id,
                    tag_id=tid,
                    town_id=business.town_id,
                    status=bt_status,
                    created_by_user_id=actor_user_id,
                )
            )
        await self.session.flush()
        return await self.list_business_tags(business.id)

    async def list_attributes_for_categories(
        self, category_ids: list[UUID]
    ) -> list[CategoryAttribute]:
        if not category_ids:
            return []
        rows = (
            (
                await self.session.execute(
                    select(CategoryAttribute)
                    .where(
                        CategoryAttribute.category_id.in_(category_ids),
                        CategoryAttribute.is_active.is_(True),
                    )
                    .order_by(CategoryAttribute.sort_order.asc(), CategoryAttribute.key.asc())
                )
            )
            .scalars()
            .all()
        )
        return list(rows)

    async def validate_business_attributes(
        self, *, category_ids: list[UUID], attributes: dict[str, Any]
    ) -> dict[str, Any]:
        """Validate submitted attributes against active CategoryAttribute definitions."""
        if not attributes:
            return {}
        defs = await self.list_attributes_for_categories(category_ids)
        def_by_key = {d.key: d for d in defs}

        cleaned: dict[str, Any] = {}
        for key, value in attributes.items():
            attr_def = def_by_key.get(key)
            if attr_def is None:
                raise AppError(
                    code="VALIDATION_ERROR",
                    message=f"Attribute '{key}' is not configured for the selected categories.",
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                )
            if value is None:
                continue
            vtype = attr_def.value_type
            rules = attr_def.validation_rules or {}
            if vtype == AttributeValueType.BOOLEAN:
                if not isinstance(value, bool):
                    raise AppError(
                        code="VALIDATION_ERROR",
                        message=f"Attribute '{key}' must be a boolean.",
                        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    )
                cleaned[key] = value
            elif vtype == AttributeValueType.NUMBER:
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    raise AppError(
                        code="VALIDATION_ERROR",
                        message=f"Attribute '{key}' must be a number.",
                        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    )
                if "min" in rules and value < rules["min"]:
                    raise AppError(
                        code="VALIDATION_ERROR",
                        message=f"Attribute '{key}' must be >= {rules['min']}.",
                        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    )
                if "max" in rules and value > rules["max"]:
                    raise AppError(
                        code="VALIDATION_ERROR",
                        message=f"Attribute '{key}' must be <= {rules['max']}.",
                        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    )
                cleaned[key] = value
            elif vtype == AttributeValueType.SELECT:
                if not isinstance(value, str):
                    raise AppError(
                        code="VALIDATION_ERROR",
                        message=f"Attribute '{key}' must be a string option.",
                        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    )
                allowed = attr_def.options or []
                if allowed and value not in allowed:
                    raise AppError(
                        code="VALIDATION_ERROR",
                        message=f"Attribute '{key}' must be one of: {', '.join(allowed)}.",
                        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    )
                cleaned[key] = value
            else:  # TEXT
                if not isinstance(value, str):
                    raise AppError(
                        code="VALIDATION_ERROR",
                        message=f"Attribute '{key}' must be text.",
                        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    )
                max_len = int(rules.get("max_length", 240))
                trimmed = value.strip()
                if len(trimmed) > max_len:
                    raise AppError(
                        code="VALIDATION_ERROR",
                        message=f"Attribute '{key}' exceeds maximum length of {max_len}.",
                        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    )
                cleaned[key] = trimmed
        return cleaned

    # --- Admin Management ---

    async def create_category_attribute(
        self,
        *,
        category_id: UUID,
        actor_user_id: UUID,
        key: str,
        label_en: str,
        label_te: str | None,
        value_type: AttributeValueType,
        options: list[str] | None,
        is_filterable: bool,
        is_required: bool,
        validation_rules: dict[str, Any],
        sort_order: int,
    ) -> CategoryAttribute:
        cat = await self.session.get(Category, category_id)
        if cat is None:
            raise AppError(
                code="NOT_FOUND",
                message="Category not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        norm_key = SLUG_RE.sub("_", key.strip().lower()).strip("_")[:64]
        exists = (
            await self.session.execute(
                select(CategoryAttribute.id).where(
                    CategoryAttribute.category_id == category_id,
                    CategoryAttribute.key == norm_key,
                )
            )
        ).scalar_one_or_none()
        if exists is not None:
            raise AppError(
                code="CONFLICT",
                message=f"Attribute key '{norm_key}' already exists for this category.",
                status_code=status.HTTP_409_CONFLICT,
            )
        attr = CategoryAttribute(
            category_id=category_id,
            key=norm_key,
            label_en=label_en.strip(),
            label_te=label_te.strip() if label_te else None,
            value_type=value_type,
            options=options,
            is_filterable=is_filterable,
            is_required=is_required,
            validation_rules=validation_rules,
            is_active=True,
            sort_order=sort_order,
        )
        self.session.add(attr)
        await self.session.flush()
        self.session.add(
            AuditLog(
                actor_user_id=actor_user_id,
                action="category_attribute.created",
                entity_type="category_attribute",
                entity_id=attr.id,
                after_state={"category_id": str(category_id), "key": norm_key},
            )
        )
        await self.session.flush()
        return attr

    async def moderate_tag(
        self,
        *,
        tag_id: UUID,
        actor_user_id: UUID,
        new_status: TagStatus,
        is_active: bool | None = None,
        name_te: str | None = None,
        transliterations: list[str] | None = None,
    ) -> Tag:
        tag = await self.session.get(Tag, tag_id)
        if tag is None:
            raise AppError(
                code="NOT_FOUND",
                message="Tag not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        before = {"status": tag.status.value, "is_active": tag.is_active}
        tag.status = new_status
        if is_active is not None:
            tag.is_active = is_active
        elif new_status in (TagStatus.REJECTED, TagStatus.INACTIVE):
            tag.is_active = False
        elif new_status == TagStatus.APPROVED:
            tag.is_active = True
        if name_te is not None:
            tag.name_te = name_te.strip() or None
        if transliterations is not None:
            tag.transliterations = [t.strip()[:80] for t in transliterations if t.strip()][:10]

        # Propagate status to linked business_tags
        bt_rows = list(
            (await self.session.execute(select(BusinessTag).where(BusinessTag.tag_id == tag.id)))
            .scalars()
            .all()
        )
        for bt in bt_rows:
            if new_status == TagStatus.APPROVED:
                bt.status = BusinessTagStatus.APPROVED
            elif new_status in (TagStatus.REJECTED, TagStatus.INACTIVE):
                bt.status = BusinessTagStatus.REJECTED

        self.session.add(
            AuditLog(
                actor_user_id=actor_user_id,
                action="tag.moderated",
                entity_type="tag",
                entity_id=tag.id,
                before_state=before,
                after_state={"status": tag.status.value, "is_active": tag.is_active},
            )
        )
        await self.session.flush()
        return tag

    async def update_category_attribute(
        self,
        *,
        category_id: UUID,
        attribute_id: UUID,
        actor_user_id: UUID,
        updates: dict[str, Any],
    ) -> CategoryAttribute:
        attr = (
            await self.session.execute(
                select(CategoryAttribute).where(
                    CategoryAttribute.id == attribute_id,
                    CategoryAttribute.category_id == category_id,
                )
            )
        ).scalar_one_or_none()
        if attr is None:
            raise AppError(
                code="NOT_FOUND",
                message="Category attribute not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        for field, value in updates.items():
            setattr(attr, field, value)
        await self.session.flush()
        self.session.add(
            AuditLog(
                actor_user_id=actor_user_id,
                action="category_attribute.updated",
                entity_type="category_attribute",
                entity_id=attr.id,
                after_state={"updated_fields": sorted(updates.keys())},
            )
        )
        await self.session.flush()
        return attr

    async def delete_category_attribute(
        self, *, category_id: UUID, attribute_id: UUID, actor_user_id: UUID
    ) -> None:
        attr = (
            await self.session.execute(
                select(CategoryAttribute).where(
                    CategoryAttribute.id == attribute_id,
                    CategoryAttribute.category_id == category_id,
                )
            )
        ).scalar_one_or_none()
        if attr is None:
            raise AppError(
                code="NOT_FOUND",
                message="Category attribute not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        attr.is_active = False
        self.session.add(
            AuditLog(
                actor_user_id=actor_user_id,
                action="category_attribute.deactivated",
                entity_type="category_attribute",
                entity_id=attr.id,
                after_state={"is_active": False},
            )
        )
        await self.session.flush()

    async def list_admin_tags(
        self, *, status_filter: TagStatus | None = None, category_id: UUID | None = None
    ) -> list[Tag]:
        stmt = select(Tag)
        if status_filter is not None:
            stmt = stmt.where(Tag.status == status_filter)
        if category_id is not None:
            stmt = stmt.where(Tag.category_id == category_id)
        stmt = stmt.order_by(Tag.created_at.desc()).limit(200)
        return list((await self.session.execute(stmt)).scalars().all())

    async def create_admin_tag(
        self,
        *,
        actor_user_id: UUID,
        name_en: str,
        name_te: str | None,
        transliterations: list[str],
        category_id: UUID | None,
    ) -> Tag:
        cleaned = validate_tag_phrase(name_en)
        norm = normalize_tag_key(cleaned)
        exists = (
            await self.session.execute(select(Tag.id).where(Tag.normalized_key == norm))
        ).scalar_one_or_none()
        if exists is not None:
            raise AppError(
                code="CONFLICT",
                message=f"Tag '{cleaned}' already exists.",
                status_code=status.HTTP_409_CONFLICT,
            )
        if category_id is not None:
            cat = await self.session.get(Category, category_id)
            if cat is None:
                raise AppError(
                    code="NOT_FOUND",
                    message="Category not found.",
                    status_code=status.HTTP_404_NOT_FOUND,
                )
        base_slug = slugify_tag(cleaned)
        slug_exists = (
            await self.session.execute(select(Tag.id).where(Tag.slug == base_slug))
        ).scalar_one_or_none()
        slug = f"{base_slug}-{norm[:4]}" if slug_exists else base_slug
        tag = Tag(
            slug=slug,
            name_en=cleaned,
            name_te=name_te.strip() if name_te else None,
            transliterations=[t.strip()[:80] for t in transliterations if t.strip()][:10],
            normalized_key=norm,
            category_id=category_id,
            status=TagStatus.APPROVED,
            is_active=True,
            created_by_user_id=actor_user_id,
        )
        self.session.add(tag)
        await self.session.flush()
        self.session.add(
            AuditLog(
                actor_user_id=actor_user_id,
                action="tag.created",
                entity_type="tag",
                entity_id=tag.id,
                after_state={"slug": tag.slug, "status": tag.status.value},
            )
        )
        await self.session.flush()
        return tag

    # --- Merchant Category Suggestion & Admin Approval ---

    async def suggest_category(
        self,
        *,
        actor_user_id: UUID,
        name_en: str,
        name_te: str | None = None,
        parent_id: UUID | None = None,
    ) -> tuple[Category, bool]:
        """Suggest a missing category (pending admin approval); prevents duplicates."""
        cleaned = SPACE_RE.sub(" ", name_en.strip())
        if len(cleaned) < 2 or len(cleaned) > 80:
            raise AppError(
                code="VALIDATION_ERROR",
                message="Category name must be between 2 and 80 characters.",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
        slug = slugify_tag(cleaned)[:80]
        existing = (
            await self.session.execute(
                select(Category).where(
                    or_(func.lower(Category.name_en) == cleaned.lower(), Category.slug == slug)
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            return existing, True

        if parent_id is not None:
            parent = await self.session.get(Category, parent_id)
            if parent is None or not parent.is_active:
                raise AppError(
                    code="VALIDATION_ERROR",
                    message="Selected parent category is invalid.",
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                )

        cat = Category(
            parent_id=parent_id,
            slug=slug,
            name_en=cleaned,
            name_te=name_te.strip()[:120] if name_te and name_te.strip() else None,
            sort_order=999,
            is_active=False,
        )
        self.session.add(cat)
        await self.session.flush()
        self.session.add(
            AuditLog(
                actor_user_id=actor_user_id,
                action="category.suggested",
                entity_type="category",
                entity_id=cat.id,
                after_state={"slug": cat.slug, "name_en": cat.name_en, "is_active": False},
            )
        )
        await self.session.flush()
        return cat, False

    async def list_all_categories(self) -> list[Category]:
        return list(
            (
                await self.session.execute(
                    select(Category).order_by(
                        Category.is_active.asc(), Category.sort_order.asc(), Category.name_en.asc()
                    )
                )
            )
            .scalars()
            .all()
        )

    async def set_category_active(
        self, *, category_id: UUID, actor_user_id: UUID, is_active: bool
    ) -> Category:
        cat = await self.session.get(Category, category_id)
        if cat is None:
            raise AppError(
                code="NOT_FOUND",
                message="Category not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        before = {"is_active": cat.is_active}
        cat.is_active = is_active
        if is_active and cat.sort_order == 999:
            cat.sort_order = 50
        self.session.add(
            AuditLog(
                actor_user_id=actor_user_id,
                action="category.status_updated",
                entity_type="category",
                entity_id=cat.id,
                before_state=before,
                after_state={"is_active": is_active},
            )
        )
        await self.session.flush()
        return cat

    async def approve_pending_tags_for_business(self, business_id: UUID) -> int:
        """Auto-approve pending search tags attached to a business when the business is approved.

        Rejected or blocked tags are never overridden.
        """
        rows = (
            await self.session.execute(
                select(BusinessTag, Tag)
                .join(Tag, Tag.id == BusinessTag.tag_id)
                .where(BusinessTag.business_id == business_id)
            )
        ).all()
        approved_count = 0
        for bt, tag in rows:
            if tag.status == TagStatus.PENDING:
                tag.status = TagStatus.APPROVED
                tag.is_active = True
            if bt.status == BusinessTagStatus.PENDING and tag.status == TagStatus.APPROVED:
                bt.status = BusinessTagStatus.APPROVED
                approved_count += 1
        if approved_count > 0:
            await self.session.flush()
        return approved_count
